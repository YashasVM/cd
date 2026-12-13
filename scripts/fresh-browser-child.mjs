import { readFile } from 'node:fs/promises';
import { stopChild } from './harness.mjs';

// Read evidence after stopping the child, including its signal-handler flush.
export async function collectBrowserTrial(browser, path, deadlineMs) {
  let timer, code, error, results;
  try {
    code = await Promise.race([browser.done, new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error('browser comparison deadline exceeded')), deadlineMs);
    })]);
  } catch (failure) { error = failure; }
  finally {
    clearTimeout(timer);
    // Windows terminates immediately on kill('SIGTERM'). Give the child a
    // chance to flush its partial report before falling back to a hard stop.
    if (browser.child.connected) {
      browser.child.send('interrupt', () => {});
      await Promise.race([browser.done.catch(() => {}), new Promise(resolve => {
        timer = setTimeout(resolve, 3000);
      })]);
      clearTimeout(timer);
    }
    await stopChild(browser.child);
  }
  try { results = JSON.parse(await readFile(path, 'utf8')); }
  catch (failure) { error ??= failure; }
  return { code, error, results };
}
