const child_process = require('child_process');
function handle(req) {
    const cmd = '/bin/true';
    child_process.exec(cmd);   // constant command -> safe
}
