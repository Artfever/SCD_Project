let webgl: boolean | undefined;

/** Whether this browser can make a WebGL context. Asked once; the test context is released at once. */
export function webglAvailable(): boolean {
  if (webgl !== undefined) return webgl;
  try {
    const canvas = document.createElement('canvas');
    const context = canvas.getContext('webgl2') ?? canvas.getContext('webgl');
    context?.getExtension('WEBGL_lose_context')?.loseContext();
    webgl = context !== null && context !== undefined;
  } catch {
    webgl = false;
  }
  return webgl;
}
