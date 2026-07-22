const child_process = require('child_process');
function handle(req) {
    const cmd = req.get('cmd');
    child_process.exec(cmd);   // cmd-injection: tainted command
}
