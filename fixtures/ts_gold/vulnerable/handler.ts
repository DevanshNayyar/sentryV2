import * as cp from 'child_process';
export function handleRequest(cmd: string): void {
  cp.exec(cmd); // SINK: child_process.exec
}
