// The quiet background: real chess tactics play out at the edges of the screen.
// Each one is a legal position, written with ordinary square names.
const TACTICS = [
  { // Fork: the knight checks the king and attacks the rook at once.
    side: "left", mover: "♞", from: "d5", to: "c7", targets: ["e8", "a8"],
    white: [["♚", "b1"]], black: [["♚", "e8"], ["♜", "a8"], ["♟", "b7"]],
  },
  { // Skewer: the king must step aside and the queen behind it falls.
    side: "right", mover: "♜", from: "f1", to: "h1", targets: ["h5", "h8"],
    white: [["♚", "f3"]], black: [["♚", "h5"], ["♛", "h8"]],
  },
  { // Pin: the knight can't move without exposing its king.
    side: "left", mover: "♝", from: "d3", to: "b5", targets: ["c6", "e8"],
    white: [["♚", "a2"]], black: [["♞", "c6"], ["♚", "e8"], ["♟", "a7"]],
  },
  { // Back-rank mate: the king is shut in by its own pawns.
    side: "right", mover: "♜", from: "e1", to: "e8", targets: ["g8"],
    white: [["♚", "g2"]], black: [["♚", "g8"], ["♟", "f7"], ["♟", "g7"], ["♟", "h7"]],
  },
];
const LENGTH = 8;                 // seconds per tactic
const STAGGER = LENGTH / 2;       // the two sides take turns
const IVORY = "#f3ebd8", BRASS = "#dfb95f";
const ease = (t) => ((t = Math.min(1, Math.max(0, t))), t * t * (3 - 2 * t));

export function createTactics(canvas) {
  const ctx = canvas.getContext("2d");
  let time = 0, width = 0, height = 0, size = 0, narrow = false;

  const center = (square, side) => {
    const file = square.charCodeAt(0) - 97, rank = Number(square[1]);
    const x = side === "left" ? file * size : width - (8 - file) * size;
    return [x + size / 2, height - (rank - 0.5) * size];
  };

  function piece(glyph, [x, y], white) {
    ctx.font = `${size * 0.74}px "Segoe UI Symbol", "Noto Sans Symbols 2", "Apple Symbols", sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.lineWidth = 1.4;
    // U+FE0E asks for the plain text glyph instead of an emoji.
    if (white) { ctx.fillStyle = IVORY; ctx.fillText(glyph + "︎", x, y); }
    else { ctx.strokeStyle = IVORY; ctx.strokeText(glyph + "︎", x, y); }
  }

  function arrow(a, b, progress) {
    const angle = Math.atan2(b[1] - a[1], b[0] - a[0]);
    const full = Math.hypot(b[0] - a[0], b[1] - a[1]) - size * 0.36;
    const start = size * 0.34, end = start + (full - start) * progress;
    ctx.save();
    ctx.translate(...a);
    ctx.rotate(angle);
    ctx.strokeStyle = ctx.fillStyle = BRASS;
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.moveTo(start, 0); ctx.lineTo(end - 8, 0);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(end, 0); ctx.lineTo(end - 13, -7); ctx.lineTo(end - 13, 7);
    ctx.fill();
    ctx.restore();
  }

  function play(tactic, t) {
    const { side, mover, from, to, targets, white, black } = tactic;
    const visible = ease(t / 1) * ease((LENGTH - t) / 1.2);
    const moved = ease((t - 1.4) / 1), threat = ease((t - 2.6) / 0.9);
    const [a, b] = [center(from, side), center(to, side)];
    ctx.globalAlpha = 0.2 * visible;
    for (const [glyph, square] of white) piece(glyph, center(square, side), true);
    for (const [glyph, square] of black) piece(glyph, center(square, side), false);
    piece(mover, [a[0] + (b[0] - a[0]) * moved, a[1] + (b[1] - a[1]) * moved], true);
    if (!threat) return;
    ctx.globalAlpha = 0.3 * visible * threat;
    for (const target of targets) {
      const at = center(target, side);
      arrow(b, at, threat);
      ctx.beginPath();
      ctx.arc(...at, size * 0.43, 0, Math.PI * 2);
      ctx.stroke();
    }
  }

  function board() {
    ctx.fillStyle = IVORY;
    ctx.globalAlpha = 0.028;
    for (let rank = 0; rank * size < height; rank++) {
      for (let file = 1 - (rank % 2); file * size < width; file += 2) {
        ctx.fillRect(file * size, height - (rank + 1) * size, size, size);
      }
    }
  }

  function draw() {
    const scale = canvas.width / width;
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.clearRect(0, 0, width, height);
    board();
    // Side by side on wide screens, one at a time where they would overlap.
    const every = narrow ? LENGTH : STAGGER;
    const slot = Math.floor(time / every), t = time % every;
    play(TACTICS[slot % TACTICS.length], t);
    if (slot && !narrow) play(TACTICS[(slot - 1) % TACTICS.length], t + STAGGER);
    ctx.globalAlpha = 1;
  }

  return {
    step(seconds) { time += seconds; draw(); },
    seek(seconds) { time = seconds; draw(); },
    resize() {
      [width, height] = [canvas.clientWidth, canvas.clientHeight];
      if (!width) return;
      // An even number of squares across, so both sides share one board and a1 stays dark,
      // and small enough that all eight ranks fit the height.
      size = width / Math.max(8, 2 * Math.ceil(width / (height / 4)));
      narrow = width / size < 10;
      const scale = 1; // the CSS blur hides the difference on sharper screens
      [canvas.width, canvas.height] = [Math.round(width * scale), Math.round(height * scale)];
      draw();
    },
  };
}
