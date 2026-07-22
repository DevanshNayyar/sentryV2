<?php
require 'lib.php';
function handleRequest($cmd) {
  return system($cmd); // SINK: system
}
