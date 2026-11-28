// Types of the Emscripten module (scripts/build_wasm.sh); the files are build outputs.
declare module '*/wasm/vibefta.mjs' {
  interface FtaModule {
    cwrap(name: string, ret: string | null, args: string[]): (...a: unknown[]) => unknown;
  }
  const createFta: (opts?: { locateFile?: (path: string) => string }) => Promise<FtaModule>;
  export default createFta;
}
