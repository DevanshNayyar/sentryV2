require 'digest'
def handle(data)
  Digest.hexdigest('SHA256', data)  # SHA-256 strong algorithm (string arg) -> SILENT
end
