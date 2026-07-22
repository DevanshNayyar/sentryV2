require 'digest'
def handle(data)
  Digest.hexdigest('MD5', data)   # SINK: MD5 weak algorithm (string arg) -> FIRES
end
