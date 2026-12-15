// The opening scene. A chess knight drops onto the page and the name rises next to it.
// Then the piece steps back, a hidden knight's tour flips it square by square into a
// galloping rider, and the rider leaps over the name and scatters into squares.
// Pressing the button "انطلق" calls the rider: it charges in and strikes the button with
// its lance, and only then is the button switched on.
// The horse is drawn in a 480×320 box, facing left. One em of the name is 128 units.
const W = 480, H = 320, GROUND = 290;
const IVORY = "#f3ebd8", SHADE = "#a9b79c", DARK = "#0b2318", BRASS = "#dfb95f";
const TAU = Math.PI * 2;

// --- small helpers -------------------------------------------------------
const lerp = (a, b, t) => a + (b - a) * t;
const ease = (t) => t * t * (3 - 2 * t);
const clamp = (t) => Math.min(1, Math.max(0, t));
// Angles are measured from "straight down"; positive swings forward (left).
const reach = ([x, y], degrees, length) => {
  const angle = (degrees * Math.PI) / 180;
  return [x - Math.sin(angle) * length, y + Math.cos(angle) * length];
};
// Smooth, looping interpolation through keyframes [[phase, a, b, ...], ...].
function pose(frames, phase) {
  phase = ((phase % 1) + 1) % 1;
  const n = frames.length;
  let i = frames.findLastIndex((frame) => frame[0] <= phase);
  const at = (k) => frames[((k % n) + n) % n];
  const start = at(i)[0], end = i + 1 < n ? at(i + 1)[0] : 1 + at(0)[0];
  const t = (phase - start) / (end - start);
  return at(i).slice(1).map((_, k) => {
    const [p0, p1, p2, p3] = [-1, 0, 1, 2].map((d) => at(i + d)[k + 1]);
    return 0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
      + (3 * p1 - p0 - 3 * p2 + p3) * t * t * t);
  });
}

// --- the gallop ----------------------------------------------------------
// One stride of each leg, starting when the hoof lands. Absolute angles.
const FRONT = [ // forearm, cannon, hoof
  [0, 34, 32, 50], [0.12, 2, 0, 34], [0.25, -34, -36, -22], [0.38, -24, -74, -120],
  [0.55, 22, -78, -130], [0.7, 58, -22, -70], [0.86, 60, 40, 22],
];
const HIND = [ // thigh, gaskin, cannon, hoof
  [0, 46, -4, 30, 46], [0.12, 26, -28, 2, 34], [0.25, 2, -54, -36, -14], [0.38, 4, -64, -76, -106],
  [0.55, 34, -52, -40, -92], [0.72, 60, -28, 8, -40], [0.87, 62, -4, 36, 22],
];

// A limb segment that tapers from width a to width b.
function taper(ctx, p, q, a, b) {
  const angle = Math.atan2(q[1] - p[1], q[0] - p[0]);
  const nx = Math.sin(angle), ny = -Math.cos(angle);
  ctx.moveTo(p[0] + nx * a, p[1] + ny * a);
  ctx.lineTo(q[0] + nx * b, q[1] + ny * b);
  ctx.arc(q[0], q[1], b, angle - Math.PI / 2, angle + Math.PI / 2);
  ctx.lineTo(p[0] - nx * a, p[1] - ny * a);
  ctx.arc(p[0], p[1], a, angle + Math.PI / 2, angle + Math.PI * 1.5);
}

function hoof(ctx, p, degrees) {
  ctx.save();
  ctx.translate(...p);
  ctx.rotate((degrees * Math.PI) / 180);
  ctx.beginPath();
  ctx.moveTo(-4, -3);
  ctx.lineTo(4, -3);
  ctx.lineTo(5.5, 8);
  ctx.lineTo(-8.5, 8);
  ctx.closePath();
  ctx.fill();
  ctx.restore();
}

function leg(ctx, root, angles, lengths, widths, color) {
  ctx.fillStyle = color;
  let p = root;
  ctx.beginPath();
  angles.slice(0, -1).forEach((angle, i) => {
    const q = reach(p, angle, lengths[i]);
    taper(ctx, p, q, widths[i], widths[i + 1]);
    p = q;
  });
  const foot = reach(p, angles.at(-1), 11);
  taper(ctx, p, foot, widths.at(-1), 4);
  ctx.fill("nonzero");
  hoof(ctx, foot, angles.at(-1));
}

const frontLeg = (ctx, x, y, angles, color) =>
  leg(ctx, [x, y], angles, [52, 38], [12.5, 6.2, 4.6], color);
const hindLeg = (ctx, x, y, angles, color) =>
  leg(ctx, [x, y], angles, [42, 47, 41], [23, 14, 6.4, 4.6], color);

// --- the leap --------------------------------------------------------------
// The same joints from take-off to landing: fold the front legs, push off with the
// hind ones, tuck those as well, then reach for the ground.
const LEAP_FRONT = [
  [0, 40, -30, -70], [0.22, 84, -62, -110], [0.6, 76, -44, -95], [0.86, 50, 26, 30], [1, 34, 32, 50],
];
const LEAP_HIND = [
  [0, -4, -44, -24, -8], [0.2, -24, -60, -56, -66], [0.5, 14, -84, -74, -112], [0.82, 44, -62, -36, -80],
  [1, 60, -28, 8, -40],
];
function along(frames, u) {
  const i = Math.max(1, frames.findIndex((frame) => frame[0] >= u));
  const [a, b] = [frames[i - 1], frames[i]];
  const t = ease(clamp((u - a[0]) / (b[0] - a[0])));
  return a.slice(1).map((value, k) => lerp(value, b[k + 1], t));
}
const mix = (a, b, t) => a.map((value, k) => lerp(value, b[k], t));

// Hair and cloth: a ribbon whose free end waves.
function ribbon(ctx, from, length, width, droop, phase, color, sway = 7) {
  const points = Array.from({ length: 9 }, (_, i) => {
    const t = i / 8;
    return [from[0] + length * t, from[1] + droop * t * t + Math.sin(phase * TAU - t * 4.2) * sway * t,
      width * Math.sin(Math.PI * Math.min(1, 0.22 + t * 0.78))];
  });
  ctx.fillStyle = color;
  ctx.beginPath();
  points.forEach(([x, y, w], i) => ctx[i ? "lineTo" : "moveTo"](x, y - w));
  points.reverse().forEach(([x, y, w]) => ctx.lineTo(x, y + w));
  ctx.closePath();
  ctx.fill();
}

const shape = (path) => new Path2D(path);
const BODY = shape(`M173 158 C176 138 190 124 208 119 C226 121 238 131 258 131 C280 131 292 117 314 118
  C336 120 350 136 349 158 C348 178 334 190 316 190 C296 190 282 199 254 201 C228 203 206 203 192 196
  C178 188 171 174 173 158 Z`);
const NECK = shape(`M214 120 C196 106 176 84 152 62 C146 57 136 57 131 63 C128 74 132 86 139 95
  C150 110 162 134 172 170 C186 186 210 160 214 120 Z`);
const HEAD = shape(`M150 58 C146 52 140 47 135 46 L137 32 L128 43 C120 46 115 52 110 60 C102 70 92 80 83 89
  C78 94 76 101 80 106 C84 111 91 111 97 108 C104 109 109 106 112 101 C120 101 130 99 138 94
  C148 88 156 70 150 58 Z`);

// `leap` runs from 0 at take-off to 1 at landing, and is null on the ground.
function drawRider(ctx, phase, leap = null) {
  // Near both ends the gallop and the leap are mixed, so no joint ever jerks.
  const air = leap === null ? 0 : ease(clamp(Math.min(leap, 1 - leap) / 0.14));
  const stride = Math.sin(phase * TAU) * (1 - air), bob = Math.cos(phase * TAU) * (1 - air);
  const rise = leap === null ? 0 : Math.sin(leap * TAU); // above 0 on the way up, below on the way down
  const front = (offset, late) => mix(pose(FRONT, phase + offset), along(LEAP_FRONT, clamp((leap ?? 0) - late)), air);
  const hind = (offset, late) => mix(pose(HIND, phase + offset), along(LEAP_HIND, clamp((leap ?? 0) - late)), air);
  ctx.save();
  // The whole body rocks: the hindquarters rise as the front legs land.
  ctx.translate(255, 165 + bob * 6);
  ctx.rotate(stride * 0.055 + rise * 0.27);
  ctx.translate(-255, -165);

  // Far-side legs, darker so the near ones read clearly.
  hindLeg(ctx, 316, 152, hind(0.88, 0.05), SHADE);
  frontLeg(ctx, 196, 176, front(0.5, 0.07), SHADE);
  ribbon(ctx, [342, 130], 92, 10, 34 + rise * 26, phase, IVORY, 11);

  ctx.fillStyle = IVORY;
  hindLeg(ctx, 322, 150, hind(0, 0), IVORY);
  frontLeg(ctx, 200, 178, front(0.62, 0), IVORY);
  ctx.fillStyle = IVORY;
  ctx.fill(BODY);

  // Neck and head nod against the stride.
  ctx.save();
  ctx.translate(200, 145);
  ctx.rotate(-stride * 0.07 - 0.1 - rise * 0.14);
  ctx.translate(-200, -145);
  for (let i = 0; i < 6; i++) {
    const t = i / 5;
    ribbon(ctx, [lerp(140, 200, t), lerp(54, 108, t)], 42, 6, 9, phase + t * 0.35, i % 2 ? SHADE : IVORY, 6);
  }
  ctx.fillStyle = IVORY;
  ctx.fill(NECK);
  ctx.fill(HEAD);
  ctx.fillStyle = DARK;
  ctx.beginPath();
  ctx.ellipse(121, 66, 3.6, 2.5, -0.6, 0, TAU);
  ctx.ellipse(86, 98, 2.2, 1.6, -0.6, 0, TAU);
  ctx.fill();
  // Bridle
  ctx.strokeStyle = DARK;
  ctx.lineWidth = 2.2;
  ctx.beginPath();
  ctx.moveTo(96, 77); ctx.lineTo(108, 103);
  ctx.moveTo(130, 50); ctx.lineTo(137, 92);
  ctx.moveTo(101, 90); ctx.lineTo(137, 80);
  ctx.stroke();
  ctx.restore();

  // Saddle cloth
  ctx.fillStyle = "#2c7350";
  ctx.strokeStyle = BRASS;
  ctx.lineWidth = 2.4;
  ctx.beginPath();
  ctx.moveTo(226, 124); ctx.quadraticCurveTo(255, 135, 288, 122);
  ctx.lineTo(294, 172); ctx.lineTo(268, 182); ctx.lineTo(236, 180);
  ctx.closePath();
  ctx.fill(); ctx.stroke();

  // The rider absorbs the bounce, so moves less than the horse.
  ctx.translate(0, -bob * 2.5);
  ctx.save();
  ctx.translate(258, 122);
  ctx.rotate(-0.16 + stride * 0.035 - rise * 0.24);
  ctx.translate(-258, -122);
  ribbon(ctx, [262, 66], 104, 23, 26 + rise * 40, phase + 0.15, "#b8923f", 12);   // cape
  ctx.fillStyle = IVORY;                                             // torso
  ctx.fill(shape("M241 124 C240 104 238 84 243 70 C250 61 268 61 275 70 C280 88 278 106 276 126 Z"));
  ctx.fill(shape("M248 64 L270 64 L267 54 L251 54 Z"));
  ctx.fill(shape("M243 46 C243 30 253 22 262 22 C273 22 279 31 278 43 L276 58 L250 59 L246 53 Z")); // helmet
  ribbon(ctx, [264, 21], 46, 7, 10 + rise * 12, phase + 0.4, BRASS, 7);           // plume
  ctx.strokeStyle = DARK;
  ctx.lineWidth = 2.6;
  ctx.beginPath();
  ctx.moveTo(243, 42); ctx.lineTo(261, 42);                          // visor slit
  ctx.moveTo(241, 108); ctx.lineTo(278, 109);                        // belt
  ctx.stroke();
  ctx.restore();

  // Leg in the stirrup, then the lance, then the arm that holds it.
  ctx.lineJoin = ctx.lineCap = "round";
  const limb = (points, width, color) => {
    ctx.strokeStyle = color; ctx.lineWidth = width;
    ctx.beginPath(); points.forEach((p, i) => ctx[i ? "lineTo" : "moveTo"](...p)); ctx.stroke();
  };
  const legPath = [[262, 126], [229, 150], [241, 190]];
  limb(legPath, 22, DARK); limb(legPath, 16, IVORY);
  limb([[241, 191], [229, 194]], 10, IVORY);
  ctx.save();
  ctx.translate(232, 102);
  ctx.rotate(0.05 + stride * 0.03);
  limb([[110, 8], [-196, -16]], 5, BRASS);
  ctx.fillStyle = BRASS;
  ctx.fill(shape("M-194 -20 L-222 -18 L-194 -11 Z"));
  ribbon(ctx, [-186, -24], 36, 7, -10, phase + 0.6, IVORY, 4);
  ctx.restore();
  const arm = [[256, 78], [262, 102], [231, 103]];
  limb(arm, 17, DARK); limb(arm, 11, IVORY);
  ctx.restore();
}

// --- the chess piece (same drawing as knight.svg) --------------------------
const PIECE = shape(`M43 2 L48 15 C59 25 63 39 60 53 C57 69 47 78 46 94 L27 94 C27 80 39 73 43.5 60 C44.5 56 44.5 53 43.5 50 C40 54 36 55.5 32 56.5 L28.5 62.5 C27 65.5 23 66.5 20 65 L13.5 62 C10.5 60 10 56 11.8 53 L23 35 C25.5 27 29 20 36.5 14.5 Z M52 13 C63 20 77 21 92 11 C90 27 79 35 67.5 33 C64 25 59 18 52 13 Z M68.8 37 C78 39 88 37 99 28 C96.5 45 84 54 69 52 C70 47 70 42 68.8 37 Z M68.2 56 C76 57 86 55 96 47.5 C92 63 79 72 63.5 70 C66 65.5 67.7 61 68.2 56 Z M61.5 74 C69 75.5 78 74 87 67.5 C82.5 84 69 94 50 94 C51 86 57 81 61.5 74 Z M26 98 H71 C72 102 77 104 80 107 H17 C20 104 25 102 26 98 Z M13 110.5 H84 V117 H13 Z`);
const EYE = shape("M30 31 C32 27 36.5 26 39 27.5 C37 31.5 33 32.5 30 31 Z");
const CUTS = shape("M43.5 50 C48.5 45 49.5 38 46.5 31 M15.5 55.8 L18.3 54.3 M19 61.8 L25.5 58.5");
const PIECE_SIZE = 1.2;
// Stands with the middle of its base on (x, y). Squashed, it gets wider and lower.
function drawPiece(ctx, x, y, squash = 0) {
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(PIECE_SIZE * (1 + squash * 0.6), PIECE_SIZE * (1 - squash));
  ctx.translate(-48.5, -117);
  ctx.fillStyle = IVORY;
  ctx.fill(PIECE);
  ctx.fillStyle = ctx.strokeStyle = DARK;
  ctx.fill(EYE);
  ctx.lineWidth = 2; ctx.lineCap = "round";
  ctx.stroke(CUTS);
  ctx.restore();
}

// --- the knight's tour -------------------------------------------------------
const COLS = 12, ROWS = 8, TILE = W / COLS, SQUARES = COLS * ROWS;
const START = 90; // under the piece's base; the tour circles the edge and ends in the middle
const JUMPS = [[1, 2], [2, 1], [2, -1], [1, -2], [-1, -2], [-2, -1], [-2, 1], [-1, 2]];

// Warnsdorff's rule (1823): always jump to the square with the fewest ways onward.
// Ties go to the square nearest the edge. Returns the squares in visiting order.
export function knightsTour(start) {
  const visited = new Set([start]), path = [start];
  const onward = (square) => JUMPS
    .map(([dx, dy]) => [(square % COLS) + dx, Math.floor(square / COLS) + dy])
    .filter(([x, y]) => x >= 0 && x < COLS && y >= 0 && y < ROWS)
    .map(([x, y]) => y * COLS + x)
    .filter((next) => !visited.has(next));
  const fromCentre = (q) => Math.hypot((q % COLS) - (COLS - 1) / 2, Math.floor(q / COLS) - (ROWS - 1) / 2);
  while (path.length < SQUARES) {
    const options = onward(path.at(-1))
      .map((square) => [onward(square).length, -fromCentre(square), square])
      .sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    if (!options.length) return null; // stuck: this start doesn't work
    visited.add(options[0][2]);
    path.push(options[0][2]);
  }
  return path;
}

// --- timeline (seconds) ------------------------------------------------------
const EM = 128;
const INTRO = 2.5, PAUSE = 0.8, REST = 11;   // the opening, then a breath, then a rest between leaps
const STEP_BACK = 0.3, HOP = 0.4, TOUR = 1.3, FLIP = 0.38, STRIDE = 0.56;
const RUN = 2.25, SPEED_UP = 0.8, LEAP = 1.35; // RUN is when the rider starts to move
const FLOAT = 0.35;                          // how much time slows down at the top of the leap
const TAKE_OFF = RUN + SPEED_UP, LANDING = TAKE_OFF + LEAP;
const SCATTER = LANDING + 0.22, BACK = LANDING + 0.85, RIDE = BACK + 0.9;
// The charge, in seconds from the press: in from the edge of the window, the lance in the
// button, a jolt back, gone.
const GALLOP = 0.85, HIT = GALLOP, BURST = HIT + 0.42;
const TIP = [11, 73];      // the point of the lance, where drawRider draws it
const HEAL = 4.5;          // seconds the crack in the button takes to close
const HEIGHT = 1.0 * EM;
// The first jumps are slow enough to follow, then the tour picks up speed.
const landing = (step) => (TOUR - FLIP) * (step / (SQUARES - 1)) ** 0.62;
const overshoot = (t) => 1 + 2.4 * (t - 1) ** 3 + 1.4 * (t - 1) ** 2;
const warp = (u) => u + (FLOAT * Math.sin(u * TAU)) / TAU;
const wobble = (t) => (t > 0 ? Math.exp(-6 * t) * Math.sin(17 * t) : 0);

// `name` holds one element per letter, `slot` marks where the piece belongs, and the
// rider charges at `target` on the canvas `field`.
export function createStage(canvas, name, slot, field = null, target = null) {
  const ctx = canvas.getContext("2d"), fctx = field?.getContext("2d");
  const ghost = document.createElement("canvas"); // the rider of the charge, for breaking up
  const back = document.createElement("canvas"), front = document.createElement("canvas");
  const noise = Float32Array.from({ length: 200 }, Math.random);
  const path = knightsTour(START);
  const order = path.reduce((steps, square, step) => ((steps[square] = step), steps), []);
  const letters = [...name.children], dot = name.querySelector(".i");
  let time = 0, scale = 1, place = null, aim = null;
  let strike = null; // { at: seconds since the press, hit: what to do when the lance goes in }

  // Where everything stands, in units, measured from the real name on the page.
  function measure() {
    const box = canvas.getBoundingClientRect(), em = parseFloat(getComputedStyle(name).fontSize);
    const unit = EM / em, at = (x) => (x - box.left) * unit;
    const probe = name.appendChild(document.createElement("span"));
    probe.style.cssText = "display:inline-block;width:0;height:0";
    const ground = (probe.getBoundingClientRect().bottom - box.top) * unit;
    probe.remove();
    const text = name.getBoundingClientRect(), stand = slot.getBoundingClientRect();
    const from = at(text.right) + 1.55 * EM, to = at(text.left) - 1.6 * EM;
    const speed = ((from - to) / LEAP) * (1 + FLOAT);
    scale = canvas.width / (box.width * unit);
    place = {
      ground, from, to, speed, middle: (box.width * unit) / 2, home: at((stand.left + stand.right) / 2),
      start: from + (speed * SPEED_UP) / 2,
      letters: letters.map((letter) => at(text.left) + (letter.offsetLeft - letters[0].offsetLeft + letter.offsetWidth / 2) * unit),
    };
    // The moment the hind hooves pass over the dot of the "i".
    const over = place.letters[letters.indexOf(dot)];
    let u = 0;
    while (u < 1 && riderX(TAKE_OFF + u * LEAP) + 0.5 * EM > over) u += 0.01;
    place.kick = TAKE_OFF + u * LEAP;
    aim = null;
    if (field && target && field.clientWidth && target.offsetParent) {
      // In pixels of the field. The rider stands so that its lance meets the button's edge.
      const area = field.getBoundingClientRect(), button = target.getBoundingClientRect();
      // One unit of the drawing: the rider is about 2.3 buttons tall, smaller where the window
      // leaves little room beside the button, so more of it shows.
      const room = area.right - button.right + 0.25 * button.height;
      // And never so big that the hooves go below the window.
      const below = (innerHeight - button.top - button.height / 2 - 6) / (GROUND - TIP[1]);
      const tall = 0.85 * button.height / 100;
      const size = Math.min(below, Math.max(0.55, Math.min(1, room / (330 * tall))) * tall);
      const middle = button.top + button.height / 2 - area.top;
      const hit = button.right - area.left - 0.12 * button.height + (W / 2 - TIP[0]) * size;
      aim = { size, hit, ground: middle + (GROUND - TIP[1]) * size, start: area.width + 150 * size, sharp: field.width / area.width };
    }
  }

  function riderX(t) {
    if (t < RUN) return place.start;
    if (t < TAKE_OFF) return place.start - (place.speed * (t - RUN) ** 2) / (2 * SPEED_UP);
    if (t < LANDING) return lerp(place.from, place.to, warp((t - TAKE_OFF) / LEAP));
    return place.to - place.speed * (t - LANDING) * (1 - 0.16 * (t - LANDING));
  }

  const toWorld = () => ctx.setTransform(scale, 0, 0, scale, 0, 0);
  function paint(target, scene) {
    const context = target.getContext("2d");
    context.setTransform(1, 0, 0, 1, 0, 0);
    context.clearRect(0, 0, target.width, target.height);
    context.setTransform(target.width / W, 0, 0, target.width / W, 0, 0);
    scene(context);
  }

  function puff(x, t, strength) {
    if (t <= 0 || t > 0.7) return;
    ctx.fillStyle = IVORY;
    for (let i = 0; i < 18; i++) {
      const life = t / (0.45 + noise[i] * 0.25);
      if (life >= 1) continue;
      const way = (i % 2 ? 1 : -1) * (14 + noise[i + 20] * 62) * strength;
      ctx.globalAlpha = 0.4 * (1 - life);
      ctx.beginPath();
      ctx.arc(x + way * Math.sqrt(life), place.ground - 3 - noise[i + 40] * 30 * strength * life * (1.6 - life),
        (1.4 + noise[i + 60] * 3) * (0.6 + life), 0, TAU);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
  }

  // Dust behind the hooves and lines of ground rushing past.
  function dust(x, t, strength) {
    if (strength <= 0) return;
    ctx.fillStyle = ctx.strokeStyle = IVORY;
    for (let i = 0; i < 24; i++) {
      const life = (t * 1.7 + noise[i]) % 1;
      ctx.globalAlpha = 0.3 * strength * Math.sin(Math.PI * life);
      ctx.beginPath();
      ctx.arc(x + lerp(noise[i + 30] * 70, 150 + noise[i + 60] * 110, life), place.ground - life * 30 * noise[i + 90],
        1.2 + life * 3.2, 0, TAU);
      ctx.fill();
    }
    ctx.lineWidth = 1.4;
    for (let i = 0; i < 6; i++) {
      const along = (t * 1.5 + noise[i + 120]) % 1;
      ctx.globalAlpha = 0.24 * strength * Math.sin(Math.PI * along);
      ctx.beginPath();
      ctx.moveTo(x - 220 + along * 440, place.ground + 2 + i * 3.4);
      ctx.lineTo(x - 180 + along * 440 + noise[i] * 50, place.ground + 2 + i * 3.4);
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }

  // --- the piece ---
  // It arrives as a knight moves: down first, then across.
  function arrive(t, x) {
    if (t <= 0) return;
    const down = clamp(t / 0.34), across = ease(clamp((t - 0.4) / 0.3));
    ctx.globalAlpha = clamp(t / 0.16);
    const squash = 0.16 * Math.max(0, wobble(t - 0.34) * 1.6);
    drawPiece(ctx, x + 0.62 * EM * (1 - across), place.ground - 1.35 * EM * (1 - down * down), squash);
    ctx.globalAlpha = 1;
    puff(x + 0.62 * EM, t - 0.34, 0.6);
  }
  function hop(t, from, to, height) {
    const u = clamp(t / HOP);
    drawPiece(ctx, lerp(from, to, u), place.ground - height * 4 * u * (1 - u), t > HOP ? 0.14 * Math.max(0, wobble(t - HOP) * 1.6) : 0);
    puff(to, t - HOP, 0.5);
  }

  // --- squares ---
  const corner = (x, lift) => [Math.round((x - W / 2) * scale), Math.round((place.ground - GROUND - lift) * scale)];

  // `t` runs from 0 (all chess piece) to TOUR (all rider).
  function tour(t, x) {
    const size = back.width / COLS, [left, top] = corner(x, 0);
    ctx.setTransform(1, 0, 0, 1, left, top);
    for (let square = 0; square < SQUARES; square++) {
      const x = (square % COLS) * size, y = Math.floor(square / COLS) * size;
      const turn = clamp((t - landing(order[square])) / FLIP);
      const image = turn < 0.5 ? front : back;
      if (turn === 0 || turn === 1) {
        ctx.drawImage(image, x, y, size, size, x, y, size, size);
        continue;
      }
      // Seen from the front, a turning tile is just squeezed sideways.
      const angle = ease(turn) * Math.PI, width = size * Math.abs(Math.cos(angle));
      const inset = x + (size - width) / 2, lift = Math.sin(angle);
      ctx.globalAlpha = lift;
      ctx.fillStyle = ((square % COLS) + Math.floor(square / COLS)) % 2 ? "#17513a" : "#3b8260";
      ctx.fillRect(inset, y, width, size);
      ctx.globalAlpha = 1;
      ctx.drawImage(image, x, y, size, size, inset, y, width, size);
    }
    trail(t, left, top);
    toWorld();
  }

  // A fading line through the last few jumps, each drawn as the L it is.
  function trail(t, left, top) {
    const zoom = back.width / W;
    ctx.setTransform(zoom, 0, 0, zoom, left, top);
    const at = (step) => [((path[step] % COLS) + 0.5) * TILE, (Math.floor(path[step] / COLS) + 0.5) * TILE];
    const landed = path.findLastIndex((_, step) => landing(step) <= t);
    if (landed < 0) return;
    ctx.strokeStyle = ctx.fillStyle = BRASS;
    ctx.lineWidth = 2; ctx.lineJoin = ctx.lineCap = "round";
    for (let step = Math.max(1, landed - 7); step <= landed; step++) {
      const age = t - landing(step), [a, b] = [at(step - 1), at(step)];
      const turn = Math.abs(a[0] - b[0]) > Math.abs(a[1] - b[1]) ? [b[0], a[1]] : [a[0], b[1]];
      ctx.globalAlpha = 0.85 * clamp(1 - age / 0.4);
      ctx.beginPath();
      ctx.moveTo(...a); ctx.lineTo(...turn); ctx.lineTo(...b);
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }

  // The rider breaks up from the lance backwards, and the squares stay behind.
  function scatter(t, x) {
    const size = back.width / COLS, [left, top] = corner(x, 0);
    ctx.setTransform(1, 0, 0, 1, left, top);
    for (let square = 0; square < SQUARES; square++) {
      const col = square % COLS, row = Math.floor(square / COLS), chance = noise[square];
      const life = clamp((t - (col / COLS) * 0.42 - chance * 0.12) / 0.42);
      if (life === 1) continue;
      const left = 1 - ease(life), width = size * left;
      const x = col * size + (size - width) / 2 + size * (2.6 + chance * 2) * life * life;
      const y = row * size + (size - width) / 2 - size * (0.3 + chance * 1.5) * life;
      ctx.globalAlpha = left;
      ctx.drawImage(back, col * size, row * size, size, size, x, y, width, width);
    }
    ctx.globalAlpha = 1;
    toWorld();
  }

  // --- the charge ---
  function charge(t) {
    if (!fctx || !field.width) return;
    fctx.setTransform(1, 0, 0, 1, 0, 0);
    fctx.clearRect(0, 0, field.width, field.height);
    const since = t - HIT;
    wound(since, Math.max(0, since));
    if (!aim || t > BURST + 0.7) return;
    const u = clamp(t / GALLOP);
    // Faster and faster until the lance goes in, then thrown back a little.
    const x = since < 0 ? lerp(aim.start, aim.hit, u ** 1.25) : aim.hit + 26 * aim.size * (1 - Math.exp(-14 * since));
    const rear = since < 0 ? 0 : 0.09 * Math.exp(-7 * since) * Math.sin(Math.min(since, 0.2) * 16);
    const { size, ground, sharp } = aim;
    if (t < BURST) {
      fctx.setTransform(sharp * size, 0, 0, sharp * size, sharp * x, sharp * ground);
      gallopDust(t, since);
      fctx.rotate(-rear);
      fctx.translate(-W / 2, -GROUND);
      drawRider(fctx, (t / STRIDE) * 1.15);
    } else {
      breakUp(t - BURST, x);
    }
    sparks(since);
  }

  function gallopDust(t, since) {
    const fade = clamp(t / 0.2) * clamp(1 - since / 0.4);
    fctx.fillStyle = IVORY;
    for (let i = 0; i < 16; i++) {
      const life = (t * 1.9 + noise[i]) % 1;
      fctx.globalAlpha = 0.28 * fade * Math.sin(Math.PI * life);
      fctx.beginPath();
      fctx.arc(lerp(40, 220, life) + noise[i + 30] * 60, -life * 26 * noise[i + 90], 2 + life * 5, 0, TAU);
      fctx.fill();
    }
    fctx.globalAlpha = 1;
  }

  // Brass sparks from the point of the lance, and bits of the button flying off.
  function sparks(since) {
    if (since <= 0 || since > 0.8) return;
    const { size, hit, ground, sharp } = aim;
    const tip = [hit + (TIP[0] - W / 2) * size, ground + (TIP[1] - GROUND) * size];
    fctx.setTransform(sharp, 0, 0, sharp, 0, 0);
    for (let i = 0; i < 26; i++) {
      const life = since / (0.35 + noise[i + 140] * 0.4);
      if (life >= 1) continue;
      const angle = (noise[i + 100] - 0.5) * 2.4 + (i % 3 ? 0 : Math.PI);
      const speed = (60 + noise[i + 120] * 170) * size * 2.2;
      const x = tip[0] - Math.cos(angle) * speed * since, y = tip[1] + Math.sin(angle) * speed * since + 260 * since * since;
      fctx.globalAlpha = 1 - life;
      if (i % 4 === 0) { // a bit of the button
        fctx.fillStyle = "#1d5a40";
        fctx.save(); fctx.translate(x, y); fctx.rotate(since * 12 * (noise[i] - 0.5));
        fctx.fillRect(-3, -2, 6, 4); fctx.restore();
      } else {
        fctx.strokeStyle = i % 3 ? BRASS : "#fff2c8";
        fctx.lineWidth = 1.6;
        fctx.beginPath();
        fctx.moveTo(x, y);
        fctx.lineTo(x + Math.cos(angle) * 7 * (1 - life), y - Math.sin(angle) * 7 * (1 - life));
        fctx.stroke();
      }
    }
    fctx.globalAlpha = 1;
  }

  // The rider breaks up into squares, like the one up at the name.
  function breakUp(t, x) {
    const { size, ground, sharp } = aim;
    ghost.width = Math.max(COLS, Math.round((W * size * sharp) / COLS) * COLS);
    ghost.height = (ghost.width / COLS) * ROWS;
    paint(ghost, (context) => drawRider(context, (BURST / STRIDE) * 1.15));
    const tile = ghost.width / COLS, left = (x - (W / 2) * size) * sharp, top = (ground - GROUND * size) * sharp;
    fctx.setTransform(1, 0, 0, 1, left, top);
    for (let square = 0; square < SQUARES; square++) {
      const col = square % COLS, row = Math.floor(square / COLS), chance = noise[square];
      const life = clamp((t - (col / COLS) * 0.3 - chance * 0.1) / 0.4);
      if (life === 1) continue;
      const keep = 1 - ease(life), width = tile * keep;
      fctx.globalAlpha = keep;
      fctx.drawImage(ghost, col * tile, row * tile, tile, tile,
        col * tile + (tile - width) / 2 + tile * (2 + chance * 2) * life * life,
        row * tile + (tile - width) / 2 - tile * (0.4 + chance * 1.4) * life, width, width);
    }
    fctx.globalAlpha = 1;
  }

  // What the strike does to the button: a jolt, a flash, a crack that closes again.
  function wound(since, healing = 0) {
    if (!target) return;
    const crack = since < 0 ? 0 : clamp(since / 0.06) * clamp(1 - healing / HEAL);
    target.style.setProperty("--jolt", `${(since > 0 ? -wobble(since) * 7 : 0).toFixed(2)}px`);
    target.style.setProperty("--flash", (since > 0 ? Math.exp(-7 * since) : 0).toFixed(3));
    target.style.setProperty("--crack", crack.toFixed(3));
  }

  // --- the scenes ---
  function intro(t) {
    const step = t - 1.0;
    if (step < 0) arrive(t - 0.12, place.middle);
    else hop(step, place.middle, place.home, 0.45 * EM);
    letters.forEach((letter, i) => {
      const u = clamp((t - 1.14 - i * 0.07) / 0.5);
      move(letter, 0.55 * (1 - overshoot(u)), 1, clamp(u * 2.5));
    });
    const fall = t - 1.85, down = clamp(fall / 0.26);
    moveDot(-1.3 * (1 - down * down) - 0.16 * Math.abs(wobble(fall - 0.26)), 0, fall > 0 ? 1 : 0);
  }

  function rest() {
    drawPiece(ctx, place.home, place.ground);
    letters.forEach((letter) => move(letter, 0, 1, 1));
    moveDot(0, 0, 1);
  }

  function ride(t) {
    const x = riderX(t), leap = t > TAKE_OFF && t < LANDING ? (t - TAKE_OFF) / LEAP : null;
    const way = leap === null ? 0 : warp(leap), lift = HEIGHT * 4 * way * (1 - way);
    const first = t - STEP_BACK, half = (place.home + place.start) / 2, flipping = first - 2 * HOP - 0.1;
    if (first < 0) drawPiece(ctx, place.home, place.ground, 0.13 * ease(t / STEP_BACK));
    else if (first < HOP) hop(first, place.home, half, 0.5 * EM);
    else if (flipping < 0) hop(first - HOP, half, place.start, 0.5 * EM);
    else if (t < SCATTER + 1) {
      if (flipping < TOUR || t > SCATTER) paint(back, (context) => drawRider(context, t / STRIDE));
      dust(x, t, leap === null ? clamp((t - RUN + 0.5) / 0.6) * clamp((SCATTER + 0.6 - t) / 0.5) : 0);
      if (flipping < TOUR) tour(flipping, x);
      else if (t > SCATTER) scatter(t - SCATTER, x);
      else {
        ctx.save();
        ctx.translate(x - W / 2, place.ground - GROUND - lift);
        drawRider(ctx, t / STRIDE, leap);
        ctx.restore();
      }
    }
    puff(place.from + 70, t - TAKE_OFF, 0.9);
    puff(place.to - 50, t - LANDING + 0.04, 1.4);
    arrive(t - BACK, place.home);

    // The letters duck under the horse and bounce when it lands.
    letters.forEach((letter, i) => {
      const near = (x - place.letters[i]) / EM, duck = leap === null ? 0 : Math.exp(-near * near) * Math.sin(leap * Math.PI);
      const shake = wobble(t - LANDING - Math.abs(place.letters[i] - place.to) / EM * 0.035);
      move(letter, -0.07 * shake, 1 - 0.15 * duck, 1);
    });
    // A hoof just brushes the dot of the "i". It flies up, and finds its place again.
    const loose = t - place.kick, fly = clamp(loose / 0.95);
    moveDot(-0.62 * 4 * fly * (1 - fly) - 0.13 * Math.abs(wobble(loose - 0.95)), 540 * fly, 1);
  }

  function move(letter, y, height, opacity) {
    letter.style.transform = y || height !== 1 ? `translateY(${y.toFixed(4)}em) scaleY(${height.toFixed(4)})` : "";
    letter.style.opacity = opacity === 1 ? "" : opacity;
  }
  function moveDot(y, turn, opacity) {
    dot.style.setProperty("--dot-y", `${y.toFixed(4)}em`);
    dot.style.setProperty("--dot-turn", `${turn.toFixed(1)}deg`);
    dot.style.setProperty("--dot-opacity", opacity);
  }

  // Seconds into the current ride, or below 0 while the piece is resting.
  const riding = () => {
    const t = time - INTRO - PAUSE;
    return t < 0 ? t : t % (RIDE + REST) < RIDE ? t % (RIDE + REST) : (t % (RIDE + REST)) - RIDE - REST;
  };
  function draw() {
    if (!place) return;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    toWorld();
    if (time < INTRO) intro(time);
    else if (riding() < 0) rest();
    else ride(riding());
    if (strike) charge(strike.at);
  }

  return {
    step(seconds) {
      time += seconds;
      if (strike) {
        strike.at += seconds;
        if (strike.at >= HIT && strike.hit) { strike.hit(); strike.hit = null; }
        if (strike.at > HIT + HEAL) { strike = null; charge(BURST + 1); wound(-1); }
      }
      draw();
    },
    // Sends the rider at the button; `hit` runs as the lance goes in. Without a place to
    // ride to, it runs at once.
    charge(hit) {
      if (place) measure(); // the button may have moved since, as it slides up
      if (!aim || strike?.at < HIT) return hit();
      strike = { at: 0, hit };
    },

    seek(seconds) { time = seconds; draw(); },
    // Skips the opening, for people who asked for less motion.
    settle() { this.seek(INTRO); },
    // Starts the next leap right away, if the piece is resting.
    go() { if (time >= INTRO && riding() < 0) time -= riding(); },
    // Puts the letters back, as the results page shows the same name.
    leave() { letters.forEach((letter) => move(letter, 0, 1, 1)); moveDot(0, 0, 1); this.land(); },
    // Ends a charge at once, as if the lance had gone in.
    land() {
      strike?.hit?.();
      if (strike) { strike = null; charge(BURST + 1); }
      wound(-1);
    },
    resize() {
      if (!canvas.clientWidth) return;
      const sharp = Math.min(2, devicePixelRatio);
      [canvas.width, canvas.height] = [Math.round(canvas.clientWidth * sharp), Math.round(canvas.clientHeight * sharp)];
      if (field?.clientWidth) [field.width, field.height] = [Math.round(field.clientWidth * sharp), Math.round(field.clientHeight * sharp)];
      measure();
      for (const layer of [back, front]) {
        layer.width = Math.max(1, Math.round((W * scale) / COLS)) * COLS; // whole pixels, so no seams
        layer.height = (layer.width / COLS) * ROWS;
      }
      paint(front, (context) => drawPiece(context, W / 2, GROUND));
      draw();
    },
  };
}
