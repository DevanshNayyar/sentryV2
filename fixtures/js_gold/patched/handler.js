// Gold patched JS sample for lang.javascript adapter-polarity gate.
// The handler reaches only child_process.execFile (benign, same module, not exec).
const cp = require('child_process');

function handleRequest(cmd) {
  cp.execFile('/bin/ls', [cmd]); // SAFE: child_process.execFile, not exec
}

module.exports = { handleRequest };
