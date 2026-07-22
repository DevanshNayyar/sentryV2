import * as crypto from 'crypto';
export function handle(data: string): string {
    return crypto.createHash('md5').update(data).digest('hex');   // weak -> FIRES (reuses JS entry)
}
