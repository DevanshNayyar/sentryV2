<?php
require 'lib.php';
function handleRequest($cmd) {
  return escapeshellcmd($cmd); // SAFE: escapeshellcmd
}
