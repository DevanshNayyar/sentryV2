const crypto = require('crypto');

function handle(data) {
    return crypto.createHash('md5').update(data).digest('hex');  // SINK: MD5 weak hash -> FIRES
}

module.exports = { handle };
