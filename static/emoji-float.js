// Shared emoji float animation — used by participant.html and static/new/code.html
// A button in the floating reactions window (static/reactions-float.js) floats its emoji in
// THAT window, smaller, so it stays inside the little window.
window.showDesktopEmojiFloat = function(emoji, btn) {
  const doc = btn ? btn.ownerDocument : document;
  const win = doc.defaultView || window;
  const inFloatingWindow = doc !== document;
  const el = doc.createElement('div');
  el.textContent = emoji;
  el.style.cssText = 'position:fixed;font-size:' + (inFloatingWindow ? '3rem' : '8rem') + ';z-index:10000;pointer-events:none';
  let startX, startY;
  if (btn) {
    const rect = btn.getBoundingClientRect();
    startX = rect.left + rect.width / 2;
    startY = rect.top;
  } else {
    startX = 80;
    startY = win.innerHeight - 100;
  }
  el.style.left = startX + 'px';
  el.style.top = startY + 'px';
  doc.body.appendChild(el);

  const duration = 2500 + Math.random() * 1500;
  const riseHeight = inFloatingWindow ? 180 : 500;
  const driftX = (Math.random() * 2 - 1) * 50;
  const steps = 20;
  const keyframes = [];
  for (let i = 0; i <= steps; i++) {
    const t = i / steps;
    keyframes.push({
      transform: `translate(calc(-50% + ${t * driftX}px), calc(-50% + ${-riseHeight * t}px)) scale(${1 + t * 0.3})`,
      opacity: t < 0.4 ? 1 : 1 - (t - 0.4) / 0.6,
      offset: t
    });
  }
  const anim = el.animate(keyframes, { duration, easing: 'ease-out', fill: 'forwards' });
  anim.onfinish = () => el.remove();
};
