// Fast routing estimate for the floorplan page (no DOM, also runs in node for tests).
//
// A coarse global router: the outline is cut into G x G um cells; every net is routed cell to cell
// around the blocks (nothing crosses a block, as in top.py's router), and each cell boundary holds
// only as many tracks as its free length allows. Boundaries that need more tracks than they have
// are where the real router (glayout.floorplan) is likely to fail. Metal3 horizontal, Metal4 vertical.
(function (root) {
  const DEF = { G: 8, pitch: 0.8, util: 0.52, clear: 0.6, reach: 2.0, iters: 14 };

  // free length of the segment [a, b] minus the intervals in `cuts`
  function freeLen(a, b, cuts) {
    cuts.sort((p, q) => p[0] - q[0]);
    let at = a, free = 0;
    for (const [lo, hi] of cuts) {
      if (hi <= at) continue;
      if (lo >= b) break;
      if (lo > at) free += lo - at;
      at = Math.max(at, hi);
    }
    return free + Math.max(0, b - at);
  }

  // fp: {W, H, blocks: [{id, x, y, w, h}], nets: [{name, pins: [{x, y, side, ref}]}]}, origin at (0, 0)
  function estimate(fp, opt) {
    const o = Object.assign({}, DEF, opt || {}), G = o.G;
    const nx = Math.max(1, Math.ceil(fp.W / G)), ny = Math.max(1, Math.ceil(fp.H / G)), N = nx * ny;
    const capE = new Float32Array(N), capN = new Float32Array(N);       // boundary to the east / north
    const useE = new Float32Array(N), useN = new Float32Array(N);
    const histE = new Float32Array(N), histN = new Float32Array(N);
    const bl = fp.blocks.map(b => [b.x - o.clear, b.y - o.clear, b.x + b.w + o.clear, b.y + b.h + o.clear]);
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
      const k = j * nx + i, x = (i + 1) * G, y = (j + 1) * G;
      if (i < nx - 1) capE[k] = o.util / o.pitch * freeLen(j * G, Math.min(fp.H, y),
        bl.filter(b => b[0] < x && x < b[2]).map(b => [b[1], b[3]]));
      if (j < ny - 1) capN[k] = o.util / o.pitch * freeLen(i * G, Math.min(fp.W, x),
        bl.filter(b => b[1] < y && y < b[3]).map(b => [b[0], b[2]]));
    }
    // pins -> the cell just outside the block edge
    const D = { W: [-1, 0], E: [1, 0], N: [0, 1], S: [0, -1] };
    const blocked = [], nets = [];
    for (const n of fp.nets) {
      // a block's pins on the same net are alternatives: the router needs to reach only one
      const alt = new Map(), mx = n.pins.reduce((t, p) => t + p.x, 0) / n.pins.length, my = n.pins.reduce((t, p) => t + p.y, 0) / n.pins.length;
      for (const p of n.pins) {
        const d = D[p.side], x = p.x + d[0] * o.reach, y = p.y + d[1] * o.reach;
        const bad = x < 0 || y < 0 || x > fp.W || y > fp.H ||
          fp.blocks.some(b => x > b.x && x < b.x + b.w && y > b.y && y < b.y + b.h);
        const q = { p, bad, d: Math.abs(x - mx) + Math.abs(y - my),
          cell: bad ? -1 : Math.min(ny - 1, Math.floor(y / G)) * nx + Math.min(nx - 1, Math.floor(x / G)) };
        const was = alt.get(p.ref);
        if (!was || (was.bad && !bad) || (was.bad === bad && q.d < was.d)) alt.set(p.ref, q);
      }
      const cells = [];
      for (const q of alt.values()) {
        if (q.bad) blocked.push({ net: n.name, ref: q.p.ref, x: q.p.x, y: q.p.y }); else cells.push(q.cell);
      }
      const u = [...new Set(cells)];
      const xs = u.map(c => c % nx), ys = u.map(c => Math.floor(c / nx));
      const hp = u.length ? Math.max(...xs) - Math.min(...xs) + Math.max(...ys) - Math.min(...ys) : 0;
      nets.push({ name: n.name, cells: u, hp, E: [], N: [], failed: 0 });
    }
    const order = nets.filter(n => n.cells.length > 1).sort((a, b) => a.hp - b.hp);

    // A* from a whole tree to one cell
    const dist = new Float64Array(N), from = new Int32Array(N), mark = new Int32Array(N), done = new Int32Array(N);
    let stamp = 0, press = 0.6;
    const heapK = [], heapV = [];
    function push(k, v) {
      let i = heapK.length; heapK.push(k); heapV.push(v);
      while (i) { const p = (i - 1) >> 1; if (heapK[p] <= k) break; heapK[i] = heapK[p]; heapV[i] = heapV[p]; i = p; }
      heapK[i] = k; heapV[i] = v;
    }
    function pop() {
      const v = heapV[0], k = heapK.pop(), w = heapV.pop(), n = heapK.length;
      if (n) {
        let i = 0;
        for (;;) {
          let c = 2 * i + 1; if (c >= n) break;
          if (c + 1 < n && heapK[c + 1] < heapK[c]) c++;
          if (heapK[c] >= k) break;
          heapK[i] = heapK[c]; heapV[i] = heapV[c]; i = c;
        }
        heapK[i] = k; heapV[i] = w;
      }
      return v;
    }
    const step = (cap, use, hist) => cap < 0.5 ? Infinity
      : 1 + hist + press * Math.max(0, use + 1 - cap) + 0.3 * Math.max(0, (use + 1) / cap - 0.7);
    function path(tree, goal) {
      stamp++; heapK.length = heapV.length = 0;
      const gx = goal % nx, gy = (goal / nx) | 0;
      const h = c => Math.abs(c % nx - gx) + Math.abs(((c / nx) | 0) - gy);
      for (const c of tree) { dist[c] = 0; from[c] = -1; mark[c] = stamp; push(h(c), c); }
      while (heapK.length) {
        const c = pop();
        if (done[c] === stamp) continue;
        done[c] = stamp;
        if (c === goal) return true;
        const i = c % nx, j = (c / nx) | 0;
        for (let d = 0; d < 4; d++) {
          let m, w;
          if (d === 0) { if (i === nx - 1) continue; m = c + 1; w = step(capE[c], useE[c], histE[c]); }
          else if (d === 1) { if (!i) continue; m = c - 1; w = step(capE[m], useE[m], histE[m]); }
          else if (d === 2) { if (j === ny - 1) continue; m = c + nx; w = step(capN[c], useN[c], histN[c]); }
          else { if (!j) continue; m = c - nx; w = step(capN[m], useN[m], histN[m]); }
          if (w === Infinity || done[m] === stamp) continue;
          // a small cost per bend (a via) keeps paths straight
          const f = from[c], bend = f >= 0 && (Math.abs(c - f) === 1) !== (d < 2) ? 0.4 : 0;
          const g = dist[c] + w + bend;
          if (mark[m] !== stamp || g < dist[m] - 1e-9) { mark[m] = stamp; dist[m] = g; from[m] = c; push(g + h(m), m); }
        }
      }
      return false;
    }
    function routeNet(n) {
      n.E = []; n.N = []; n.failed = 0;
      const tree = new Set([n.cells[0]]), left = new Set(n.cells.slice(1));
      const d2 = new Map([...left].map(c => [c, Infinity]));
      let last = n.cells[0];
      while (left.size) {
        let best = -1, bd = Infinity;
        for (const c of left) {
          const d = Math.abs(c % nx - last % nx) + Math.abs(((c / nx) | 0) - ((last / nx) | 0));
          if (d < d2.get(c)) d2.set(c, d);
          if (d2.get(c) < bd) { bd = d2.get(c); best = c; }
        }
        left.delete(best); last = best;
        if (tree.has(best)) continue;
        if (!path(tree, best)) { n.failed++; continue; }
        for (let c = best; from[c] >= 0; c = from[c]) {
          const f = from[c], lo = Math.min(c, f);
          if (Math.abs(c - f) === 1) { n.E.push(lo); useE[lo]++; } else { n.N.push(lo); useN[lo]++; }
          tree.add(c);
        }
      }
    }
    const over = () => {
      let s = 0;
      for (let k = 0; k < N; k++) s += Math.max(0, useE[k] - capE[k]) + Math.max(0, useN[k] - capN[k]);
      return s;
    };
    for (const n of order) routeNet(n);
    for (let it = 1; it < o.iters && over() > 0.01; it++) {
      press *= 1.6;
      for (let k = 0; k < N; k++) {
        if (useE[k] > capE[k]) histE[k] += 0.5;
        if (useN[k] > capN[k]) histN[k] += 0.5;
      }
      for (const n of order) {
        if (!n.E.some(k => useE[k] > capE[k]) && !n.N.some(k => useN[k] > capN[k])) continue;
        for (const k of n.E) useE[k]--;
        for (const k of n.N) useN[k]--;
        routeNet(n);
      }
    }
    // tight spots: neighbouring overfull boundaries merged into one
    const hot = [];
    for (let k = 0; k < N; k++) {
      const i = k % nx, j = (k / nx) | 0;
      const e = useE[k] - capE[k], n = useN[k] - capN[k];
      if (e > 0.01) hot.push({ x: (i + 1) * G, y: (j + 0.5) * G, need: useE[k], have: capE[k], dir: "E" });
      if (n > 0.01) hot.push({ x: (i + 0.5) * G, y: (j + 1) * G, need: useN[k], have: capN[k], dir: "N" });
    }
    const spots = [];
    for (const h of hot) {
      const s = spots.find(s => s.pts.some(p => Math.abs(p.x - h.x) <= 1.6 * G && Math.abs(p.y - h.y) <= 1.6 * G));
      if (s) s.pts.push(h); else spots.push({ pts: [h] });
    }
    for (const s of spots) {
      s.x = s.pts.reduce((a, p) => a + p.x, 0) / s.pts.length;
      s.y = s.pts.reduce((a, p) => a + p.y, 0) / s.pts.length;
      s.worst = s.pts.reduce((a, p) => p.need - p.have > a.need - a.have ? p : a);
    }
    spots.sort((a, b) => (b.worst.need - b.worst.have) - (a.worst.need - a.worst.have));
    const out = {};
    for (const n of nets) out[n.name] = { h: n.E.length * G, v: n.N.length * G, failed: n.failed, E: n.E, N: n.N };
    return {
      G, nx, ny, capE, capN, useE, useN, blocked, spots, nets: out, overflow: over(),
      wire: nets.reduce((a, n) => a + (n.E.length + n.N.length) * G, 0),
      failed: nets.filter(n => n.failed).map(n => n.name),
    };
  }

  // length (um) two nets run through the same cells in the same direction: an upper bound on
  // how far the real router could run them side by side
  function shared(a, b, G) {
    const e = new Set(a.E), n = new Set(a.N);
    return G * (b.E.filter(k => e.has(k)).length + b.N.filter(k => n.has(k)).length);
  }

  root.FP = { estimate, shared, DEF };
})(typeof module !== "undefined" ? module.exports : window);
