/* Timers and tweens owned by the current slide, so everything a slide starts can be cancelled.
   Offers: stop(), later(), tween(). */
let jobs = [];
const stop = () => { jobs.forEach(cancel => cancel()); jobs = []; };
const later = (ms, fn) => {
  const id = setTimeout(fn, ms);
  jobs.push(() => clearTimeout(id));
};
function tween(from, to, ms, fn, done) {
  if (calm || ms <= 0) { fn(to); done && done(); return; }
  let id, dead = 0;
  const started = performance.now();
  const frame = now => {
    if (dead) return;
    const k = clamp((now - started) / ms, 0, 1);
    const eased = k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
    fn(lerp(from, to, eased));
    k < 1 ? id = requestAnimationFrame(frame) : done && done();
  };
  id = requestAnimationFrame(frame);
  jobs.push(() => { dead = 1; cancelAnimationFrame(id); });
}
