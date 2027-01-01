// Asks for the postings at once, while the scripts that show them are still on their way. data.js takes the answers from here.
globalThis.early = Object.fromEntries(["data/jobs.json", "data/status.json", "towns.json", "trains.json"].map(path => [path, fetch(path, { cache: "no-cache" }).catch(() => null)]));
