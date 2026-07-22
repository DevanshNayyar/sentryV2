def handle
  cmd = gets
  system(cmd)   # cmd-injection: tainted stdin input
end
