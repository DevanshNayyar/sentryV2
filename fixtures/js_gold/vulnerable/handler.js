// Gold vulnerable JS sample for lang.javascript adapter-polarity gate.
// The request handler reaches child_process.exec with attacker input (the sink).
const cp = require('child_process');

function handleRequest(cmd) {
  cp.exec(cmd); // SINK: child_process.exec
}

module.exports = { handleRequest };
