// Piscine 42 theme — animated pool background (performance-tuned)
//
// Same scene as the original, engineered for weak GPUs and Firefox's slower
// canvas 2D implementation:
//   - static parts (sky, sun core, water body, tiled floor + markings) are
//     pre-rendered once into an offscreen layer and blitted per frame
//   - caustics + god rays ('lighter' composite) are drawn on a
//     half-resolution offscreen layer, then upscaled (free extra softness)
//   - clouds and the sun halo are pre-rendered sprites
//   - lane-rope beads and bubbles are batched into a few paths instead of
//     ~120 individual fill()/stroke() calls
//   - the scene is capped at ~30fps; the wheel itself animates via WAAPI on
//     the compositor and is unaffected
//
// Honors prefers-reduced-motion: draws a single static frame.

const REDUCED_MOTION = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const TAU = Math.PI * 2;
const FX_SCALE = 0.5;      // resolution of the underwater fx layer
const FRAME_MIN_MS = 29;   // ~30fps cap
const BEAD_SPACING = 22;

const bgCanvas = document.createElement('canvas');
bgCanvas.style.position = 'fixed';
bgCanvas.style.top = '0';
bgCanvas.style.left = '0';
bgCanvas.style.width = '100%';
bgCanvas.style.height = '100%';
bgCanvas.style.zIndex = '-2';
bgCanvas.style.pointerEvents = 'none';
bgCanvas.setAttribute('aria-hidden', 'true');
document.body.appendChild(bgCanvas);
// Opaque canvas: cheaper to composite, and every pixel is painted anyway
const ctx = bgCanvas.getContext('2d', { alpha: false });

let W = 0;
let H = 0;
let DPR = 1;
let staticLayer = null;
let waterGradMain = null;
let haloSprite = null;
let haloRadius = 0;
let clouds = [];
let bubbles = [];
let sparkles = [];

const fxCanvas = document.createElement('canvas');
const fxCtx = fxCanvas.getContext('2d');
let fxW = 0;
let fxH = 0;

const rand = (m, M) => Math.random() * (M - m) + m;

const waterlineY = () => H * 0.52;
const floorTopY = () => H - Math.max(H * 0.1, 52);
const sunGeom = () => ({ x: W * 0.84, y: H * 0.14, r: Math.min(W, H) * 0.05 });

// Surface wave offset at x for time t (sum of 3 sines, max ±12.5px)
function waveY(x, t) {
    return Math.sin(x * 0.0085 + t * 1.05) * 6
         + Math.sin(x * 0.014 - t * 0.65) * 4
         + Math.sin(x * 0.02 + t * 1.6) * 2.5;
}

function makeWaterGradient(c) {
    const wl = waterlineY();
    const g = c.createLinearGradient(0, wl - 12, 0, H);
    g.addColorStop(0, '#2bd0d6');
    g.addColorStop(0.35, '#0d97b4');
    g.addColorStop(0.75, '#0a6f8c');
    g.addColorStop(1, '#075469');
    return g;
}

// ---------------------------------------------------------------------------
// Pre-rendered layers & sprites (rebuilt on resize only)
// ---------------------------------------------------------------------------

// Puff offsets/radii composing one cloud, in unscaled px: [dx, dy, rx, ry]
const CLOUD_PUFFS = [
    [0, 0, 52, 16],
    [-34, 6, 30, 12],
    [36, 5, 34, 13],
    [6, -10, 30, 14],
];

function makeCloudSprite(s) {
    const pad = 3;
    const ox = 64 * s + pad;
    const oy = 24 * s + pad;
    const c = document.createElement('canvas');
    c.width = Math.ceil(134 * s) + pad * 2;
    c.height = Math.ceil(42 * s) + pad * 2;
    const cc = c.getContext('2d');
    cc.fillStyle = 'rgba(255, 255, 255, 0.78)';
    for (const [dx, dy, rx, ry] of CLOUD_PUFFS) {
        cc.beginPath();
        cc.ellipse(ox + dx * s, oy + dy * s, rx * s, ry * s, 0, 0, TAU);
        cc.fill();
    }
    return { canvas: c, ox, oy };
}

function buildHaloSprite() {
    const { r } = sunGeom();
    haloRadius = r * 4;
    const size = Math.max(2, Math.ceil(haloRadius * 2));
    haloSprite = document.createElement('canvas');
    haloSprite.width = size;
    haloSprite.height = size;
    const hc = haloSprite.getContext('2d');
    const g = hc.createRadialGradient(size / 2, size / 2, r * 0.4, size / 2, size / 2, haloRadius);
    g.addColorStop(0, 'rgba(255, 236, 170, 1)');
    g.addColorStop(1, 'rgba(255, 236, 170, 0)');
    hc.fillStyle = g;
    hc.fillRect(0, 0, size, size);
}

function drawPoolFloorInto(c) {
    const top = floorTopY();

    c.fillStyle = '#0d7c95';
    c.fillRect(0, top, W, H - top);

    // Tile grid
    c.strokeStyle = 'rgba(4, 44, 60, 0.38)';
    c.lineWidth = 1;
    c.beginPath();
    for (let x = 0; x <= W; x += 34) {
        c.moveTo(x, top);
        c.lineTo(x, H);
    }
    for (let y = top; y <= H; y += 22) {
        c.moveTo(0, y);
        c.lineTo(W, y);
    }
    c.stroke();

    // Edge highlight where floor meets water
    c.strokeStyle = 'rgba(210, 250, 255, 0.25)';
    c.lineWidth = 2;
    c.beginPath();
    c.moveTo(0, top);
    c.lineTo(W, top);
    c.stroke();

    // Dark lane band along the floor
    const mid = top + (H - top) / 2;
    c.fillStyle = 'rgba(6, 32, 44, 0.5)';
    c.fillRect(0, mid - 9, W, 18);

    // Depth markings + a mosaic easter egg
    c.font = '600 13px ui-monospace, Menlo, Consolas, monospace';
    c.fillStyle = 'rgba(230, 255, 255, 0.35)';
    c.textAlign = 'left';
    c.fillText('1m92', 14, top - 8);
    c.textAlign = 'right';
    c.fillText('4m20', W - 14, top - 8);
    c.textAlign = 'center';
    c.fillStyle = 'rgba(230, 255, 255, 0.16)';
    c.fillText('// while (piscine) { swim(); sleep(0); }', W / 2, mid + 4.5);
}

function buildStaticLayer() {
    const wl = waterlineY();

    staticLayer = document.createElement('canvas');
    staticLayer.width = bgCanvas.width;
    staticLayer.height = bgCanvas.height;
    const c = staticLayer.getContext('2d', { alpha: false });
    c.setTransform(DPR, 0, 0, DPR, 0, 0);

    // Sky (down past the deepest wave trough; the surface band repaints it)
    const sky = c.createLinearGradient(0, 0, 0, wl);
    sky.addColorStop(0, '#6ec9f0');
    sky.addColorStop(0.75, '#c9f1ff');
    sky.addColorStop(1, '#e8faff');
    c.fillStyle = sky;
    c.fillRect(0, 0, W, wl + 14);

    // Sun core (halo is a per-frame sprite)
    const { x: sx, y: sy, r: sr } = sunGeom();
    const core = c.createRadialGradient(sx - sr * 0.25, sy - sr * 0.25, sr * 0.1, sx, sy, sr);
    core.addColorStop(0, '#fffbe8');
    core.addColorStop(1, '#ffd23f');
    c.fillStyle = core;
    c.beginPath();
    c.arc(sx, sy, sr, 0, TAU);
    c.fill();

    // Water body below the deepest wave trough (the band above is dynamic)
    c.fillStyle = makeWaterGradient(c);
    c.fillRect(0, wl + 12, W, H - (wl + 12));

    drawPoolFloorInto(c);
}

function buildScene() {
    clouds = [];
    const nClouds = W < 700 ? 2 : 4;
    for (let i = 0; i < nClouds; i++) {
        const s = rand(0.7, 1.4);
        clouds.push({
            x: rand(0, W),
            y: rand(H * 0.05, H * 0.3),
            s,
            v: rand(4, 10),              // px/s drift
            sprite: makeCloudSprite(s),
        });
    }

    bubbles = [];
    const nBubbles = Math.max(12, Math.min(30, Math.round(W / 55)));
    for (let i = 0; i < nBubbles; i++) {
        bubbles.push(spawnBubble(true));
    }

    sparkles = [];
    for (let i = 0; i < 9; i++) {
        sparkles.push({
            x: rand(0, W),
            phase: rand(0, TAU),
            speed: rand(1.2, 2.6),
            size: rand(3, 7),
        });
    }
}

function spawnBubble(anywhere = false) {
    const top = waterlineY() + 60;
    const bottom = H - 10;
    return {
        x: rand(0, W),
        y: anywhere ? rand(top, bottom) : rand(bottom - 40, bottom),
        r: rand(1.8, 5.5),
        v: rand(18, 46),                 // rise speed px/s
        wob: rand(6, 16),                // wobble amplitude
        phase: rand(0, TAU),
    };
}

function resize() {
    // The background is a deliberately soft ambient scene: rendering it at
    // 1:1 CSS pixels halves-to-quarters the fill work on hidpi (Retina)
    // screens with no perceptible loss. The wheel canvas stays sharp (it has
    // its own 1000px backing store).
    DPR = 1;
    W = window.innerWidth;
    H = window.innerHeight;
    bgCanvas.width = Math.round(W * DPR);
    bgCanvas.height = Math.round(H * DPR);
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);

    fxW = Math.ceil(W * FX_SCALE);
    fxH = Math.ceil((H - waterlineY()) * FX_SCALE);
    fxCanvas.width = fxW;
    fxCanvas.height = fxH;

    buildHaloSprite();
    buildStaticLayer();
    buildScene();
    waterGradMain = makeWaterGradient(ctx);

    draw(0, 0);
}

// ---------------------------------------------------------------------------
// Per-frame scene parts
// ---------------------------------------------------------------------------

function drawFx(t) {
    const wl = waterlineY();

    fxCtx.setTransform(1, 0, 0, 1, 0, 0);
    fxCtx.clearRect(0, 0, fxW, fxH);
    // World coordinates (y from waterline down), rendered at half resolution
    fxCtx.setTransform(FX_SCALE, 0, 0, FX_SCALE, 0, -wl * FX_SCALE);
    fxCtx.globalCompositeOperation = 'lighter';

    drawCaustics(fxCtx, t);
    drawGodRays(fxCtx, t);

    ctx.drawImage(fxCanvas, 0, 0, fxW, fxH, 0, wl, fxW / FX_SCALE, fxH / FX_SCALE);
}

function drawCaustics(c, t) {
    const wl = waterlineY();
    const bottom = floorTopY();
    const rows = 7;
    const spacing = (bottom - wl - 44) / rows;
    if (spacing <= 4) return;

    for (let i = 0; i < rows; i++) {
        const y0 = wl + 36 + i * spacing;
        const alpha = Math.max(0.02, 0.055 + 0.02 * Math.sin(t * 0.9 + i));
        c.strokeStyle = `rgba(190, 255, 255, ${alpha})`;
        c.lineWidth = 2.2;
        c.beginPath();
        for (let x = 0; x <= W; x += 16) {
            const y = y0
                + 9 * Math.sin(x * 0.02 + t * 1.25 + i * 1.9)
                + 5 * Math.sin(x * 0.012 - t * 0.8 + i * 0.7);
            if (x === 0) c.moveTo(x, y);
            else c.lineTo(x, y);
        }
        c.stroke();

        // Interleaved fainter pass, phase-shifted, to weave a caustic web
        c.strokeStyle = `rgba(190, 255, 255, ${alpha * 0.55})`;
        c.beginPath();
        for (let x = 0; x <= W; x += 16) {
            const y = y0 + spacing * 0.5
                + 9 * Math.sin(x * 0.02 - t * 1.1 + i * 1.3)
                + 5 * Math.sin(x * 0.015 + t * 0.7 + i);
            if (x === 0) c.moveTo(x, y);
            else c.lineTo(x, y);
        }
        c.stroke();
    }
}

function drawGodRays(c, t) {
    const wl = waterlineY();
    for (let i = 0; i < 3; i++) {
        const xr = W * (0.22 + 0.28 * i) + 46 * Math.sin(t * 0.18 + i * 2.1);
        const alpha = Math.max(0, 0.04 + 0.022 * Math.sin(t * 0.4 + i * 1.4));
        c.fillStyle = `rgba(215, 250, 255, ${alpha})`;
        c.beginPath();
        c.moveTo(xr - 26, wl + waveY(xr - 26, t));
        c.lineTo(xr + 26, wl + waveY(xr + 26, t));
        c.lineTo(xr + 130, H);
        c.lineTo(xr - 60, H);
        c.closePath();
        c.fill();
    }
}

// The moving band between the deepest trough and highest crest; everything
// below it is the pre-rendered static water
function drawSurfaceBand(t) {
    const wl = waterlineY();
    ctx.beginPath();
    ctx.moveTo(0, wl + waveY(0, t));
    for (let x = 12; x <= W; x += 12) {
        ctx.lineTo(x, wl + waveY(x, t));
    }
    ctx.lineTo(W, wl + 13);
    ctx.lineTo(0, wl + 13);
    ctx.closePath();
    ctx.fillStyle = waterGradMain;
    ctx.fill();
}

function drawFoam(t) {
    const wl = waterlineY();

    ctx.strokeStyle = 'rgba(255, 255, 255, 0.55)';
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    for (let x = 0; x <= W; x += 16) {
        const y = wl + waveY(x, t);
        if (x === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
    }
    ctx.stroke();

    ctx.strokeStyle = 'rgba(255, 255, 255, 0.16)';
    ctx.lineWidth = 5;
    ctx.beginPath();
    for (let x = 0; x <= W; x += 16) {
        const y = wl + waveY(x, t) + 7;
        if (x === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
    }
    ctx.stroke();
}

// Beads batched into one path per color (3 fills) instead of one per bead
function drawLaneRope(t) {
    const wl = waterlineY();
    const groups = [[], [], []];          // red, foam, yellow
    const groupOf = [0, 1, 2, 1];         // color cycle: red/foam/yellow/foam
    let i = 0;
    for (let x = 8; x <= W; x += BEAD_SPACING) {
        groups[groupOf[i % 4]].push(x, wl + waveY(x, t) - 1);
        i++;
    }

    const colors = ['#ff5a5a', '#f4feff', '#ffd23f'];
    for (let g = 0; g < 3; g++) {
        const pts = groups[g];
        ctx.fillStyle = colors[g];
        ctx.beginPath();
        for (let p = 0; p < pts.length; p += 2) {
            ctx.moveTo(pts[p] + 5.5, pts[p + 1]);
            ctx.arc(pts[p], pts[p + 1], 5.5, 0, TAU);
        }
        ctx.fill();
    }
}

// Outlines and highlights batched into one stroke each
function drawBubbles(t, dt) {
    const wl = waterlineY();

    ctx.lineWidth = 1.2;
    ctx.strokeStyle = 'rgba(220, 250, 255, 0.5)';
    ctx.beginPath();
    for (let i = 0; i < bubbles.length; i++) {
        const b = bubbles[i];
        b.y -= b.v * dt;
        b.cx = b.x + Math.sin(t * 1.4 + b.phase) * b.wob * 0.4;
        if (b.y < wl + waveY(b.cx, t) + 8) {
            bubbles[i] = spawnBubble();
            bubbles[i].cx = bubbles[i].x;
        }
        const bb = bubbles[i];
        ctx.moveTo(bb.cx + bb.r, bb.y);
        ctx.arc(bb.cx, bb.y, bb.r, 0, TAU);
    }
    ctx.stroke();

    ctx.strokeStyle = 'rgba(255, 255, 255, 0.55)';
    ctx.beginPath();
    for (const b of bubbles) {
        const hx = b.cx - b.r * 0.25;
        const hy = b.y - b.r * 0.25;
        const hr = b.r * 0.55;
        ctx.moveTo(hx + Math.cos(Math.PI * 0.8) * hr, hy + Math.sin(Math.PI * 0.8) * hr);
        ctx.arc(hx, hy, hr, Math.PI * 0.8, Math.PI * 1.4);
    }
    ctx.stroke();
}

function drawSparkles(t) {
    const wl = waterlineY();
    ctx.lineWidth = 1.2;
    for (const s of sparkles) {
        const alpha = Math.max(0, Math.sin(t * s.speed + s.phase)) * 0.7;
        if (alpha < 0.05) continue;
        const y = wl + waveY(s.x, t) - 4;
        ctx.strokeStyle = `rgba(255, 255, 255, ${alpha})`;
        ctx.beginPath();
        ctx.moveTo(s.x - s.size, y);
        ctx.lineTo(s.x + s.size, y);
        ctx.moveTo(s.x, y - s.size);
        ctx.lineTo(s.x, y + s.size);
        ctx.stroke();
    }
}

function drawHalo(t) {
    const { x: sx, y: sy } = sunGeom();
    ctx.globalAlpha = 0.5 + 0.12 * Math.sin(t * 0.7);
    ctx.drawImage(haloSprite, sx - haloRadius, sy - haloRadius);
    ctx.globalAlpha = 1;
}

function drawClouds(dt) {
    for (const c of clouds) {
        c.x += c.v * dt;
        if (c.x - 120 * c.s > W) c.x = -140 * c.s;
        ctx.drawImage(c.sprite.canvas, c.x - c.sprite.ox, c.y - c.sprite.oy);
    }
}

// ---------------------------------------------------------------------------
// Main loop (~30fps; rAF keeps it in sync and pauses in background tabs)
// ---------------------------------------------------------------------------

function draw(t, dt) {
    ctx.drawImage(staticLayer, 0, 0, W, H);
    drawFx(t);
    drawSurfaceBand(t);
    drawBubbles(t, dt);
    drawLaneRope(t);
    drawFoam(t);
    drawSparkles(t);
    drawHalo(t);
    drawClouds(dt);
}

let lastDrawMs = 0;

function loop(now) {
    requestAnimationFrame(loop);
    if (now - lastDrawMs < FRAME_MIN_MS) return;
    const dt = Math.min(0.05, (now - lastDrawMs) / 1000);
    lastDrawMs = now;
    draw(now * 0.001, dt);
}

// ---------------------------------------------------------------------------
// Announcement marquee: clone the single server-rendered message just enough
// times to cover the viewport plus one loop period, then slide by exactly one
// period. Keeping the track small lets Firefox animate it on the compositor
// (it rejects async transform animations on frames bigger than the viewport).
// ---------------------------------------------------------------------------

function setupMarquee() {
    const track = document.getElementById('announcement-track');
    if (!track) return;
    const first = track.querySelector('.announcement-text');
    if (!first) return;

    const unit = first.offsetWidth + parseFloat(getComputedStyle(first).marginRight || '0');
    if (unit <= 0) return;

    const copies = Math.ceil(window.innerWidth / unit) + 1;
    while (track.children.length < copies) {
        track.appendChild(first.cloneNode(true));
    }

    track.style.setProperty('--marquee-shift', -unit + 'px');
    // constant speed (~55px/s) whatever the message length
    track.style.setProperty('--marquee-duration', (unit / 55) + 's');
    if (!REDUCED_MOTION) track.classList.add('marquee-ready');
}

let resizeTimer = null;
window.addEventListener('resize', () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
        resize();
        setupMarquee();
    }, 120);
});

resize();
setupMarquee();

if (!REDUCED_MOTION) {
    requestAnimationFrame(loop);
}
