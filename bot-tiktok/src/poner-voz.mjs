// Le pone una voz argentina a los videos que ya están en PARA SUBIR\videos-tiktok, sin volver a grabarlos.
// La voz es Piper con "Daniela" (es_AR): anda en la compu, gratis y sin cuentas ni claves.
// La primera vez baja el programa (GitHub, rhasspy/piper) y la voz (Hugging Face, rhasspy/piper-voices) a %USERPROFILE%\.boca-presidente\piper.
// Cada frase arranca en el segundo en que aparece su subtítulo. No sale nada de la compu salvo esas dos descargas.
// Uso: node src/poner-voz.mjs            (--prueba usa un tono en vez de la voz y deja el resultado en una carpeta temporal)
import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { createWriteStream, existsSync } from 'node:fs';
import { copyFile, mkdir, mkdtemp, readdir, readFile, rm, stat, writeFile } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { Readable } from 'node:stream';
import { pipeline } from 'node:stream/promises';
import { fileURLToPath } from 'node:url';

const CASA = path.join(os.homedir(), '.boca-presidente');
process.env.FFMPEG_DIR ||= path.join(CASA, 'ffmpeg', 'ffmpeg-n8.1-latest-win64-gpl-8.1', 'bin');
const { correr, duracion } = await import('./util.mjs');

const PIPER = path.join(CASA, 'piper');
const PROGRAMA = path.join(PIPER, 'prog', 'piper', 'piper.exe');
const MODELO = path.join(PIPER, 'voz', 'es_AR-daniela-high.onnx');
const SHA_MODELO = '7ceb1fc0dab349418c5b54a639ae9ee595212d7c9ea422220d8419163d5cc985';
const URL_PROGRAMA = 'https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_windows_amd64.zip';
const URL_VOZ = 'https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_AR/daniela/high/es_AR-daniela-high.onnx';
const VIDEOS = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..', 'PARA SUBIR', 'videos-tiktok');
const SALIDAS = process.env.BOT_SALIDA || path.join(CASA, 'bot-salida');
const CREDITO = 'Voz: Piper, es_AR Daniela (CC BY-SA 4.0)';
const prueba = process.argv.includes('--prueba');

async function bajar(url, destino) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`No pude bajar ${url}: ${r.status}`);
  await pipeline(Readable.fromWeb(r.body), createWriteStream(destino));
}

async function sha256(archivo) {
  const h = createHash('sha256');
  await pipeline((await import('node:fs')).createReadStream(archivo), h);
  return h.digest('hex');
}

async function instalar() {
  await mkdir(path.dirname(MODELO), { recursive: true });
  if (!existsSync(PROGRAMA)) {
    console.log('Bajando el programa de voz...');
    const zip = path.join(PIPER, 'piper.zip');
    await bajar(URL_PROGRAMA, zip);
    await mkdir(path.join(PIPER, 'prog'), { recursive: true });
    await correr(path.join(process.env.SystemRoot || 'C:\\Windows', 'System32', 'tar.exe'), ['-xf', zip, '-C', path.join(PIPER, 'prog')]);
    await rm(zip, { force: true });
  }
  if (!existsSync(MODELO)) {
    console.log('Bajando la voz (114 MB, puede tardar unos minutos)...');
    await bajar(URL_VOZ, MODELO);
    await bajar(`${URL_VOZ}.json`, `${MODELO}.json`);
    if ((await sha256(MODELO)) !== SHA_MODELO) {
      await rm(MODELO, { force: true });
      throw new Error('La voz bajada no coincide con la original: no la uso. Probá de nuevo.');
    }
  }
}

function hablar(texto, archivo) {
  return new Promise((ok, mal) => {
    const p = spawn(PROGRAMA, ['--model', MODELO, '--output_file', archivo], { stdio: ['pipe', 'ignore', 'pipe'] });
    let errores = '';
    p.stderr.on('data', (d) => (errores += d));
    p.on('error', mal);
    p.on('close', (c) => (c === 0 ? ok() : mal(new Error(`La voz falló: ${errores.slice(-500)}`))));
    p.stdin.end(`${texto.replace(/-/g, ' ')}\n`, 'utf8');
  });
}

const aSegundos = (t) => {
  const [h, m, s] = t.split(':');
  return +h * 3600 + +m * 60 + +s;
};

// Las frases salen del guion y los tiempos, de los subtítulos con los que se armó el video.
async function frasesDe(carpeta) {
  const { lineas } = JSON.parse(await readFile(path.join(carpeta, 'guion.json'), 'utf8'));
  const subs = (await readFile(path.join(carpeta, 'subtitulos.ass'), 'utf8')).split(/\r?\n/).filter((l) => /^Dialogue: \d+,[^,]+,[^,]+,Sub,/.test(l));
  if (subs.length !== lineas.length) throw new Error(`${carpeta}: hay ${lineas.length} frases y ${subs.length} subtítulos`);
  return lineas.map((texto, i) => {
    const c = subs[i].split(',');
    return { texto, inicio: aSegundos(c[1]), fin: i + 1 < subs.length ? aSegundos(subs[i + 1].split(',')[1]) : aSegundos(c[2]) + 0.8 };
  });
}

async function ponerVoz(video, carpeta, salida) {
  const frases = await frasesDe(carpeta);
  const tmp = await mkdtemp(path.join(os.tmpdir(), 'voz-'));
  try {
    const entradas = ['-i', video];
    const filtros = [];
    for (const [i, f] of frases.entries()) {
      const wav = path.join(tmp, `${i}.wav`);
      if (prueba) await correr('ffmpeg', ['-y', '-v', 'error', '-f', 'lavfi', '-i', `sine=frequency=440:duration=${Math.max(1, (f.fin - f.inicio) * 0.8).toFixed(2)}`, wav]);
      else await hablar(f.texto, wav);
      const lugar = f.fin - f.inicio - 0.1, largo = await duracion(wav);
      const apuro = largo > lugar ? Math.min(1.3, largo / lugar) : 1; // si no entra en su lugar, se apura un poco
      if (apuro > 1) console.log(`  "${f.texto}" dura ${largo.toFixed(1)} s y tiene ${lugar.toFixed(1)} s: la acelero ×${apuro.toFixed(2)}`);
      entradas.push('-i', wav);
      filtros.push(`[${i + 1}:a]aresample=44100,atempo=${apuro.toFixed(3)},adelay=${Math.round(f.inicio * 1000)}:all=1[v${i}]`);
    }
    const todos = frases.map((_, i) => `[v${i}]`).join('');
    filtros.push(`${todos}amix=inputs=${frases.length}:normalize=0:duration=longest,apad,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100[voz]`);
    await correr('ffmpeg', ['-y', '-v', 'error', ...entradas, '-filter_complex', filtros.join(';'), '-map', '0:v', '-map', '[voz]', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', salida]);
  } finally {
    await rm(tmp, { recursive: true, force: true });
  }
}

// Busca con qué carpeta del bot se armó cada video: la que tiene un video.mp4 del mismo tamaño.
async function carpetaDe(video, carpetas) {
  const peso = (await stat(video)).size;
  for (const c of carpetas) {
    const v = path.join(SALIDAS, c, 'video.mp4');
    if (existsSync(v) && (await stat(v)).size === peso) return path.join(SALIDAS, c);
  }
  return null;
}

if (!prueba) await instalar();
const destino = prueba ? await mkdtemp(path.join(os.tmpdir(), 'videos-con-voz-')) : VIDEOS;
const carpetas = (await readdir(SALIDAS)).sort().reverse();
const videos = (await readdir(VIDEOS)).filter((n) => n.endsWith(' - video.mp4'));
let hechos = 0;
for (const nombre of videos) {
  const base = nombre.replace(/ - video\.mp4$/, '');
  const salida = path.join(destino, `${base} - video con voz.mp4`);
  if (existsSync(salida)) continue;
  const video = path.join(VIDEOS, nombre);
  const carpeta = await carpetaDe(video, carpetas);
  if (!carpeta) {
    console.log(`Salteo "${nombre}": no encuentro con qué se armó.`);
    continue;
  }
  console.log(`Poniéndole la voz a "${base}"...`);
  await ponerVoz(video, carpeta, salida);
  const descripcion = await readFile(path.join(carpeta, 'descripcion.txt'), 'utf8');
  await writeFile(path.join(destino, `${base} - texto con voz.txt`), `\uFEFF${descripcion.trim()}\r\n\r\n${CREDITO}\r\n\r\nAl publicar, activá "Contenido generado con IA".\r\n`);
  hechos++;
}
console.log(hechos ? `Listo: ${hechos} video(s) con voz en ${destino}` : 'No había videos nuevos para ponerles voz.');
