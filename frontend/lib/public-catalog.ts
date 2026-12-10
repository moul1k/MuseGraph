import {
  facets,
  type Intent,
  type Match,
  type Track,
  type Weights,
} from './discovery';

type IndexedTrack = Track & { window_start: number; window_count: number };
type CatalogFile = 'tracks.json' | 'vectors.gz' | 'passages.gz';
const windowsBytes = 56;
const vectorWidths = [256, 128, 128];
const trackLimit = 10;
const basePath = process.env.NEXT_PUBLIC_MUSEGRAPH_BASE_PATH ?? '';

async function catalogFile(file: CatalogFile) {
  const response = await fetch(`${basePath}/catalog/${file}`);
  if (!response.ok)
    throw new Error(`Could not load the catalog (${response.status}).`);
  return response;
}

async function unpack(file: 'vectors.gz' | 'passages.gz') {
  const response = await catalogFile(file);
  const bytes = new Uint8Array(await response.arrayBuffer());
  if (bytes[0] !== 0x1f || bytes[1] !== 0x8b) return bytes.buffer;
  const decoded = new Blob([bytes])
    .stream()
    .pipeThrough(new DecompressionStream('gzip'));
  return new Response(decoded).arrayBuffer();
}

export async function loadPublicCatalog() {
  const response = await catalogFile('tracks.json');
  return new PublicCatalog((await response.json()) as IndexedTrack[]);
}

function bitCount(value: number) {
  value -= (value >>> 1) & 0x55555555;
  value = (value & 0x33333333) + ((value >>> 2) & 0x33333333);
  return Math.imul((value + (value >>> 4)) & 0x0f0f0f0f, 0x01010101) >>> 24;
}

function overlap(data: DataView, query: number, match: number, facet: number) {
  let leftBits = 0;
  let rightBits = 0;
  let sharedBits = 0;
  for (let offset = 8 + facet * 16; offset < 24 + facet * 16; offset += 4) {
    const left = data.getUint32(query + offset, true);
    const right = data.getUint32(match + offset, true);
    leftBits += bitCount(left);
    rightBits += bitCount(right);
    sharedBits += bitCount(left & right);
  }
  return leftBits && rightBits
    ? sharedBits / (leftBits + rightBits - sharedBits)
    : null;
}

function cosine(data: Uint8Array, left: number, right: number, width: number) {
  let dot = 0;
  let normLeft = 0;
  let normRight = 0;
  for (let i = 0; i < width; i++) {
    const a = data[left + i];
    const b = data[right + i];
    dot += a * b;
    normLeft += a * a;
    normRight += b * b;
  }
  return normLeft && normRight
    ? Math.min(1, dot / Math.sqrt(normLeft * normRight))
    : 0;
}

function rank(matches: Match[]) {
  return matches
    .sort(
      (a, b) =>
        b.score - a.score || a.track.track_id.localeCompare(b.track.track_id),
    )
    .slice(0, trackLimit);
}

export class PublicCatalog {
  private passages?: DataView;
  private vectors?: Uint8Array;

  constructor(readonly tracks: IndexedTrack[]) {}

  async preparePassages() {
    if (this.passages) return;
    const data = await unpack('passages.gz');
    const last = this.tracks.at(-1);
    if (
      !last ||
      data.byteLength !== (last.window_start + last.window_count) * windowsBytes
    ) {
      throw new Error('The passage index does not match the catalog.');
    }
    this.passages = new DataView(data);
  }

  retrieve(intent: Intent): Match[] {
    const seed = this.tracks.find(
      (track) => track.track_id === intent.track_id,
    );
    const data = this.passages;
    if (!seed || !data)
      throw new Error('The seed passage could not be loaded.');
    const query = seed.window_start * windowsBytes;
    const focus = facets.indexOf(intent.focus);
    const excluded = new Set(
      intent.excluded_artists.map((artist) => artist.toLowerCase()),
    );
    const span = (offset: number) => ({
      start: data.getFloat32(offset, true),
      end: data.getFloat32(offset + 4, true),
    });
    const results: Match[] = [];
    for (const track of this.tracks) {
      if (track === seed || excluded.has(track.artist.toLowerCase())) continue;
      let bestOffset = 0;
      let bestScore = 0;
      for (let index = 0; index < track.window_count; index++) {
        const offset = (track.window_start + index) * windowsBytes;
        const score = overlap(data, query, offset, focus) ?? 0;
        if (score <= bestScore) continue;
        if (intent.different_harmony) {
          const harmony = overlap(data, query, offset, 1);
          if (harmony === null || harmony > 0.5) continue;
        }
        bestScore = score;
        bestOffset = offset;
      }
      if (bestScore > 0) {
        results.push({
          track,
          score: bestScore,
          melody: overlap(data, query, bestOffset, 0) ?? 0,
          harmony: overlap(data, query, bestOffset, 1),
          rhythm: overlap(data, query, bestOffset, 2) ?? 0,
          evidence: { query: span(query), match: span(bestOffset) },
        });
      }
    }
    return rank(results);
  }

  async ranking(trackId: string, weights: Weights) {
    const total = weights.melody + weights.harmony + weights.rhythm;
    if (!total) return [];
    const melodyWeight = weights.melody / total;
    const harmonyWeight = weights.harmony / total;
    const rhythmWeight = weights.rhythm / total;
    const seed = this.tracks.findIndex((track) => track.track_id === trackId);
    if (seed < 0) throw new Error('The seed track is unavailable.');
    const stride = 512;
    if (!this.vectors) {
      const data = await unpack('vectors.gz');
      if (data.byteLength !== this.tracks.length * stride) {
        throw new Error('The similarity index does not match the catalog.');
      }
      this.vectors = new Uint8Array(data);
    }
    const data = this.vectors;
    const results: Match[] = [];
    for (const [index, track] of this.tracks.entries()) {
      if (index === seed) continue;
      let offset = 0;
      const [melody, harmony, rhythm] = vectorWidths.map((width) => {
        const score = cosine(
          data,
          seed * stride + offset,
          index * stride + offset,
          width,
        );
        offset += width;
        return score;
      });
      results.push({
        track,
        score:
          melody * melodyWeight +
          harmony * harmonyWeight +
          rhythm * rhythmWeight,
        melody,
        harmony,
        rhythm,
      });
    }
    return rank(results);
  }
}
