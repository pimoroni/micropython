// Test that long-running Python run by runPythonAsync() yields to the
// event loop: a timer fires mid-loop, an interrupt queued while the VM
// is yielded stops the loop, and code run from JS while the VM is
// yielded sees the __main__ globals.  runPython() does not yield.

const mp = await (await import(process.argv[2])).loadMicroPython();

await mp.runPythonAsync(
    "import jsffi\nimport js\njs.jspiProbe = jsffi.can_run_sync()",
);
if (!globalThis.jspiProbe) {
    console.log("SKIP");
    process.exit(0);
}

globalThis.timerFired = false;
setTimeout(() => {
    globalThis.timerFired = true;
}, 0);

await mp.runPythonAsync(`
import js
while not js.timerFired:
    pass
print("timer fired")
`);

setTimeout(() => {
    mp._module.ccall("mp_sched_keyboard_interrupt", "null", [], []);
}, 50);

await mp.runPythonAsync(`
try:
    while True:
        pass
except KeyboardInterrupt:
    print("KeyboardInterrupt")
`);

mp.FS.writeFile(
    "/yield_mod.py",
    "import js\ndef spin():\n    while not js.nestedDone:\n        pass\n",
);
globalThis.nestedDone = false;
setTimeout(async () => {
    await mp.runPythonAsync(
        "print('nested globals:', globals()['__name__'])",
    );
    globalThis.nestedDone = true;
}, 0);

await mp.runPythonAsync("import yield_mod\nyield_mod.spin()");

globalThis.timerFired = false;
setTimeout(() => {
    globalThis.timerFired = true;
}, 0);

mp.runPython(`
import js
for i in range(100000):
    pass
print("sync timer fired:", js.timerFired)
`);
