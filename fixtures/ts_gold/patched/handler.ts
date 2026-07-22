import * as cp from 'child_process';
export function handleRequest(cmd: string): void {
  cp.execFile('/bin/ls', [cmd]); // SAFE: child_process.execFile
}
