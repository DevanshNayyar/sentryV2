const child_process = require('child_process');
const express = require('express');
const app = express();
app.post('/run', (req, res) => {
  const cmd = req.body.cmd;
  child_process.exec(cmd);
  const region = req.query.region;
  child_process.exec(region);
  res.send('ok');
});
