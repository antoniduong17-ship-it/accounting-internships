// Train trips between Massachusetts towns on a weekday morning. The data is trains.json, made by build.py from the MBTA's
// timetable.
//
//   import { makeTrains } from "./trains.js?v=dev";
//   const trains = makeTrains(await (await fetch("trains.json")).json());
//   trains.between("Abington", "Cambridge").minutes;
//
// A trip is the one a person who knows the timetable would pick to be there by about 9: quick, with few changes, not
// much too early. Its minutes run from station to station: READY minutes on the first platform, the trains, and the
// real waits at changes. The other numbers only help to choose and never show up in the minutes.
const READY = 2;            // minutes on the platform before the first train leaves
const CHANGE = 4;           // a change must save this many minutes
const RAIL_RIDE = 8;        // a ride on commuter rail too, so that the subway wins where it is about as quick
const OTHER_STATION = 15;   // and so must starting at another station of the town than the one in its center
const NINE = 9 * 60, LATEST = NINE + 15;
// Half a minute for each minute before 9, one for each after 9, five for each after 9:15.
const offNine = m => (m < NINE ? (NINE - m) / 2 : m - NINE + 4 * Math.max(0, m - LATEST));

// Changing trains inside a station takes this long where the data says nothing else: to the next train in the same
// direction, to the other direction, between commuter trains.
const SAME_WAY = 1, OTHER_WAY = 3, RAIL_CHANGE = 3;

const SIGNS = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ";
const clock = m => Math.floor(m / 60) + ":" + String(m % 60).padStart(2, "0");

export function makeTrains(data) {
  const { stations, lines } = data;

  // ---------- towns ----------
  const inTown = new Map();                       // town: its stations, the main ones first
  for (const [town, main] of Object.entries(data.start)) inTown.set(town, [...main]);
  stations.forEach(([, , , town], s) => {
    if (!town) return;
    if (!inTown.has(town)) inTown.set(town, []);
    if (!inTown.get(town).includes(s)) inTown.get(town).push(s);
  });
  const mains = town => data.start[town] || inTown.get(town);
  // Where a trip to a town ends. Several main stations are a downtown; a trip to its outer parts isn't a trip downtown.
  const goals = town => (mains(town).length > 1 ? mains(town) : inTown.get(town));

  // ---------- the morning's trains, unpacked at the first question ----------
  let day;
  function unpack() {
    const groups = [...new Set(lines.map(line => line.group))];
    const isRail = g => lines.find(line => line.group === g).kind === "rail";
    // Everyone waiting for the same trains is at one spot: a station, a group of lines that share platforms, a direction.
    const spot = (s, g, way) => (s * groups.length + groups.indexOf(g)) * 2 + (way > 0 ? 0 : 1);
    const trains = [], leaving = [];              // leaving[minute] = [train, stop number, train, stop number, ...]
    const branchesAt = new Map();                 // "station group": the number of branches that stop there
    lines.forEach((line, l) => line.branches.forEach((branch, b) => {
      const last = branch.stops.length - 1;
      for (const s of branch.stops) {
        const key = s + " " + line.group;
        branchesAt.set(key, (branchesAt.get(key) || 0) + 1);
      }
      for (const [way, pattern, ...starts] of branch.runs) {
        let place = SIGNS.indexOf(pattern[0]), minutes = 0;
        const stops = [place], after = [0];       // places on the branch; minutes since the first stop
        for (const sign of pattern.slice(1)) {
          place++;
          if (sign === "-") continue;
          minutes += SIGNS.indexOf(sign);
          stops.push(place); after.push(minutes);
        }
        const places = way > 0 ? stops : stops.map(p => last - p), at = places.map(p => branch.stops[p]);
        const spots = at.map(s => spot(s, line.group, way));
        for (const start of starts) {
          for (let i = 0; i < at.length - 1; i++) (leaving[start + after[i]] = leaving[start + after[i]] || []).push(trains.length, i);
          trains.push({ l, b, way, rail: line.kind === "rail", places, at, spots, after, start });
        }
      }
    }));

    // Where you can be, and how much later, once you get off at a spot.
    const next = new Map();
    const link = (from, to, minutes) => { if (!next.has(from)) next.set(from, []); next.get(from).push([to, minutes]); };
    const ways = [1, -1], inside = new Set();
    // "Red" means the trains of both directions, "Red+" and "Red-" those of way 1 and way -1.
    const sides = name => (/[+-]$/.test(name) ? [[name.slice(0, -1), name.endsWith("+") ? 1 : -1]] : ways.map(way => [name, way]));
    const change = (s, from, z, to, minutes) => {
      for (const [g, a] of sides(from)) for (const [h, b] of sides(to)) {
        if (s === z && g === h) inside.add(s + " " + g);
        link(spot(s, g, a), spot(z, h, b), typeof minutes === "number" ? minutes : minutes(a, b));
      }
    };
    for (const [s, from, to, minutes] of data.changes) change(s, from, s, to, minutes);
    for (const [key, branches] of branchesAt) {
      const s = parseInt(key, 10), g = key.slice(key.indexOf(" ") + 1);
      // With one subway branch there is nothing to change to but the next train of the same line.
      if (!inside.has(key) && (isRail(g) || branches > 1)) change(s, g, s, g, isRail(g) ? RAIL_CHANGE : (a, b) => (a === b ? SAME_WAY : OTHER_WAY));
    }
    for (const [x, y, minutes] of data.walks) {
      for (const [s, z] of [[x, y], [y, x]]) for (const g of groups) for (const h of groups) {
        if (branchesAt.has(s + " " + g) && branchesAt.has(z + " " + h)) change(s, g, z, h, minutes);
      }
    }
    return { trains, leaving, next, spots: stations.length * groups.length * 2 };
  }

  // ---------- one search: the best trip from a town to every station ----------
  // It goes through the morning minute by minute and remembers, for every train and every platform, the latest start that
  // gets you there, less the minutes that changes and commuter rail must save. Later starts are always at least as good.
  const searches = new Map();
  function search(town) {
    if (searches.has(town)) return searches.get(town);
    day = day || unpack();
    const { trains, leaving, next } = day;
    const head = new Map(inTown.get(town).map(s => [s, OTHER_STATION]));
    if (mains(town).length > 1) head.clear();
    for (const s of mains(town)) head.set(s, 0);
    const here = new Float64Array(day.spots).fill(-Infinity), came = [];        // at each spot: the start, the ride before
    const aboard = new Float64Array(trains.length).fill(-Infinity), ride = [];  // on each train, the same
    const ready = [];                                                           // ready[minute]: people coming from other trains
    const best = [];
    for (let now = 0; now < leaving.length; now++) {
      for (const [to, start, from] of ready[now] || []) if (start > here[to]) { here[to] = start; came[to] = from; }
      const links = leaving[now] || [];
      for (let k = 0; k < links.length; k += 2) {
        const t = links[k], i = links[k + 1], train = trains[t], s = train.at[i], at = train.spots[i];
        let start = here[at], from = came[at];
        if (head.has(s) && now - head.get(s) > start) { start = now - head.get(s); from = null; }
        if (train.rail) start -= RAIL_RIDE;
        if (start > aboard[t]) { aboard[t] = start; ride[t] = { train, i, from }; }
        if (aboard[t] === -Infinity) continue;
        const there = train.start + train.after[i + 1], stop = train.at[i + 1], cost = there - aboard[t] + offNine(there);
        if (!best[stop] || cost < best[stop].cost) best[stop] = { cost, ride: ride[t], i: i + 1 };
        for (const [to, minutes] of next.get(train.spots[i + 1]) || []) {
          if (aboard[t] - CHANGE > here[to]) (ready[there + minutes] = ready[there + minutes] || []).push([to, aboard[t] - CHANGE, { ride: ride[t], i: i + 1 }]);
        }
      }
    }
    searches.set(town, best);
    return best;
  }

  function describe(end) {
    const legs = [];
    let first, last = end.ride.train.start + end.ride.train.after[end.i];
    for (let step = end; step; step = step.ride.from) {
      const { train, i } = step.ride, line = lines[train.l];
      first = train.start + train.after[i];
      legs.unshift({
        line: line.id, name: line.name, color: line.color, kind: line.kind,
        from: stations[train.at[i]][0], to: stations[train.at[step.i]][0],
        stops: step.i - i, minutes: train.after[step.i] - train.after[i],
        branch: train.b, start: train.places[i], end: train.places[step.i],
        departs: clock(first),
      });
    }
    return {
      minutes: READY + last - first, changes: legs.length - 1, board: legs[0].from, arrive: legs[legs.length - 1].to, legs,
      departs: clock(first), reaches: clock(last), late: last > LATEST,
    };
  }

  // ---------- what the page can ask ----------
  const answers = new Map(), paths = new Map();
  return {
    towns: new Set([...inTown.keys()].sort()),

    // The trip between two towns, null when one has no station: {minutes, changes, board, arrive, legs, departs, reaches,
    // late}. board and arrive are stations. departs and reaches are the times of the train picked, "8:32" in the
    // morning. late says that it gets there after 9:15, because no sensible train is earlier.
    // Where a leg starts at another station than the one before ended, the change is a short walk between the two.
    between(from, to) {
      if (!inTown.has(from) || !inTown.has(to)) return null;
      const key = from + ">" + to;
      if (answers.has(key)) return answers.get(key);
      let answer = null;
      if (from === to) {
        const name = stations[mains(from)[0]][0];
        answer = { minutes: 0, changes: 0, board: name, arrive: name, legs: [] };
      } else {
        const best = search(from);
        for (const s of goals(to)) if (best[s] && (!answer || best[s].cost < answer.cost)) answer = best[s];
        if (answer) answer = describe(answer);
      }
      answers.set(key, answer);
      return answer;
    },

    // The track between a leg's two stations, from the first to the last: [[latitude, longitude], ...], cut from the
    // line's own path so that it lies exactly on top of it.
    track(leg) {
      const branch = lines.find(line => line.id === leg.line).branches[leg.branch];
      if (!paths.has(branch)) paths.set(branch, decode(branch.path));
      const a = branch.at[leg.start], b = branch.at[leg.end];
      const part = paths.get(branch).slice(Math.min(a, b), Math.max(a, b) + 1);
      return a > b ? part.reverse() : part;
    },

    // A town's stations, the main ones first: [{name, lat, lon, lines: ["Red", ...]}].
    nearby(town) {
      return (inTown.get(town) || []).map(s => ({
        name: stations[s][0], lat: stations[s][1], lon: stations[s][2],
        lines: lines.filter(line => line.branches.some(b => b.stops.includes(s))).map(line => line.id),
      }));
    },
  };
}

// Google's encoded polyline with 5 decimals.
function decode(text) {
  const points = [], at = [0, 0];
  for (let i = 0; i < text.length;) {
    for (let k = 0; k < 2; k++) {
      let bits = 0, shift = 0, part;
      do { part = text.charCodeAt(i++) - 63; bits |= (part & 31) << shift; shift += 5; } while (part >= 32);
      at[k] += bits & 1 ? ~(bits >> 1) : bits >> 1;
    }
    points.push([at[0] / 1e5, at[1] / 1e5]);
  }
  return points;
}
