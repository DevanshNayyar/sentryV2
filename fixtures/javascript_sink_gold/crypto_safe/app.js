const crypto = require('crypto');

function handle(data) {
    return crypto.createHash('sha256').update(data).digest('hex');  // SHA-256 strong -> SILENT
}

module.exports = { handle };
