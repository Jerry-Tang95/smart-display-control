// Reduced-resolution triangle rasterizer for managed kiosks without WebGL.
// Uses the same meshes and camera transformations as the GPU path.
window.Guangda.software = function (canvas, groups) {
  "use strict";
  const ctx = canvas.getContext("2d");
  if (!ctx) throw Error("Drawing surface unavailable");
  const limit = Math.max(
    ...Object.values(groups)
      .flat()
      .map((g) => g.coords.length / 3),
  );
  const px = new Float32Array(limit),
    py = px.slice(),
    pz = px.slice(),
    light = px.slice(),
    rim = px.slice(),
    ycoord = px.slice();
  let width = 0,
    height = 0,
    depth,
    shade,
    edge,
    level,
    image;
  let scale, cy, sy, ct, st;
  function resize() {
    if (width === canvas.width && height === canvas.height) return;
    width = canvas.width;
    height = canvas.height;
    image = ctx.createImageData(width, height);
    depth = new Float32Array(width * height);
    shade = new Float32Array(width * height);
    edge = new Float32Array(width * height);
    level = new Float32Array(width * height);
  }
  function raster(mesh) {
    const { coords, norms, indices } = mesh;
    for (let k = 0, i = 0; k < coords.length; k += 3, i++) {
      const x = coords[k],
        y = coords[k + 1],
        z = coords[k + 2];
      const front = cy * z - sy * x;
      px[i] = width * 0.5 + scale * (cy * x + sy * z);
      py[i] = height * 0.5 - scale * (ct * y + st * front);
      pz[i] = ct * front - st * y;
      ycoord[i] = y + 0.14 * z + 0.0018 * x * x;
      const nx = cy * norms[k] + sy * norms[k + 2],
        d = cy * norms[k + 2] - sy * norms[k];
      const ny = ct * norms[k + 1] + st * d,
        nz = ct * d - st * norms[k + 1];
      const facing = nz >= 0 ? 1 : -1;
      const intensity = facing * (-0.5 * nx + 0.62 * ny + 0.55 * nz);
      light[i] = 0.18 + 0.82 * Math.max(0, intensity);
      rim[i] = (1 - Math.abs(nz)) ** 2 + 0.24 * Math.max(0, facing * nx);
    }
    for (let j = 0; j < indices.length; j += 3) {
      const a = indices[j],
        b = indices[j + 1],
        c = indices[j + 2];
      const ax = px[a],
        ay = py[a],
        bx = px[b],
        by = py[b],
        cx = px[c],
        cy = py[c];
      const minX = Math.max(0, Math.ceil(Math.min(ax, bx, cx)));
      const maxX = Math.min(width - 1, Math.floor(Math.max(ax, bx, cx)));
      const minY = Math.max(0, Math.ceil(Math.min(ay, by, cy)));
      const maxY = Math.min(height - 1, Math.floor(Math.max(ay, by, cy)));
      if (minX > maxX || minY > maxY) continue;
      const det = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy);
      if (Math.abs(det) < 0.0001) continue;
      const ux = (by - cy) / det,
        uy = (cx - bx) / det,
        vx = (cy - ay) / det,
        vy = (ax - cx) / det;
      for (let y = minY; y <= maxY; y++) {
        let u = ux * (minX - cx) + uy * (y - cy),
          v = vx * (minX - cx) + vy * (y - cy),
          i = y * width + minX;
        for (let x = minX; x <= maxX; x++, u += ux, v += vx, i++) {
          const w = 1 - u - v;
          if (u < -0.00001 || v < -0.00001 || w < -0.00001) continue;
          const z = u * pz[a] + v * pz[b] + w * pz[c];
          if (z <= depth[i]) continue;
          depth[i] = z;
          shade[i] = u * light[a] + v * light[b] + w * light[c];
          edge[i] = u * rim[a] + v * rim[b] + w * rim[c];
          level[i] = u * ycoord[a] + v * ycoord[b] + w * ycoord[c];
        }
      }
    }
  }
  function draw(keys, layer, opacity, contours) {
    if (layer !== "eyes") depth.fill(-1000);
    else shade.fill(-1);
    for (const key of keys) for (const mesh of groups[key]) raster(mesh);
    const rgba = image.data;
    for (let n = 0, k = 0; n < depth.length; n++, k += 4) {
      if (depth[n] === -1000 || shade[n] < 0) continue;
      const lit = shade[n],
        r = edge[n];
      let red,
        green,
        blue,
        alpha = opacity;
      if (layer === "focus") {
        red = 148 + 109 * lit;
        green = 64 + 157 * lit + 20 * r;
        blue = 15 + 126 * lit;
      } else if (layer === "eyes") {
        const vx = ((n % width) - width * 0.5) / scale,
          vy = (height * 0.5 - Math.floor(n / width)) / scale;
        const dx = Math.abs(cy * vx - sy * (st * vy + ct * depth[n])) - 31.9;
        const dy = ct * vy - st * depth[n] - 18.9;
        const radius = dx * dx + dy * dy;
        const f = radius < 6 ? 0.12 : radius < 32 ? 0.36 : 0.93;
        red = 182 * f;
        green = 226 * f;
        blue = 207 * f;
        if (contours) {
          red *= 0.38;
          green *= 0.68;
          blue *= 0.66;
        }
      } else if (layer === "portrait" && !contours) {
        red = 32 + 177 * lit + 68 * r;
        green = 57 + 166 * lit + 42 * r;
        blue = 53 + 141 * lit + 18 * r;
      } else {
        const stripe = layer === "portrait" ? Math.max(0, Math.cos(level[n] * 1.36) - 0.75) * 104 : 0;
        red = 7 + 44 * lit + 99 * r + stripe;
        green = 31 + 106 * lit + 76 * r + stripe;
        blue = 35 + 103 * lit + 55 * r + stripe;
        if (layer === "skin") alpha += 0.36 * r;
      }
      if (layer === "portrait" || layer === "skin") alpha *= Math.min(1, Math.max(0, (level[n] + 134) / 36));
      const background = ((1 - alpha) * rgba[k + 3]) / 255;
      const out = alpha + background;
      if (out <= 0) continue;
      rgba[k] = (red * alpha + rgba[k] * background) / out;
      rgba[k + 1] = (green * alpha + rgba[k + 1] * background) / out;
      rgba[k + 2] = (blue * alpha + rgba[k + 2] * background) / out;
      rgba[k + 3] = 255 * out;
    }
  }
  return {
    software: true,
    paint({ yaw, tilt, zoom, part, context, contours }) {
      resize();
      image.data.fill(0);
      cy = Math.cos(yaw);
      sy = Math.sin(yaw);
      ct = Math.cos(tilt);
      st = Math.sin(tilt);
      scale = zoom * 0.5 * Math.min(height / 147, width / 124);
      if (part === "surface") {
        draw(["portrait"], "portrait", 1, contours);
        draw(["eyes"], "eyes", 1, contours);
      } else {
        if (context > 0)
          draw(
            ["reference", "cheek", "upper", "lower"].filter((key) => key !== part),
            "context",
            context * 0.7,
          );
        draw([part], "focus", 1);
        draw(["surface"], "skin", 0.16);
      }
      ctx.putImageData(image, 0, 0);
    },
    dispose() {
      image = depth = shade = edge = level = null;
    },
  };
};
