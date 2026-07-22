const child_process = require('child_process');
const express = require('express');
const app = express();
app.post('/run', (req, res) => {
  const cmd = req.body.cmd;   // read but never reaches the sink
  res.send('ok');
  child_process.exec('ls -la');   // constant argument — not tainted
});
