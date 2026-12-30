/** Decides how many pixels this device can draw. Kept apart from the drawing, so that it can be tested. */
export class Pace {
  private readonly most: number;
  private readonly least: number;
  private sum = 0;
  private seen: number[] = [];
  private skip = 30; // the first frames are busy with loading
  private first = 0; // mean time of a frame with all pixels
  private settled = false;
  private crawling = 0;
  constructor(public ratio: number, least: number) { this.most = ratio; this.least = Math.min(ratio, least); }

  /** Takes the milliseconds since the last frame. Answers "less" or "more" when the ratio has changed, "stop" when 3D is hopeless here. */
  frame(gap: number): "less" | "more" | "stop" | null {
    if (gap > 1000) return null; // the tab was hidden
    if (this.skip > 0) { this.skip--; return null; }
    this.sum += gap;
    if (this.seen.push(gap) < 90 && this.sum < 3000) return null;
    // Without the slowest tenth: one hiccup while something loads says nothing about the device.
    const usual = this.seen.sort((a, b) => a - b).slice(0, Math.max(1, Math.floor(this.seen.length * 0.9))), mean = usual.reduce((a, b) => a + b, 0) / usual.length;
    this.sum = 0;
    this.seen = [];
    const smallest = this.ratio <= this.least;
    if (mean > 55 && (this.settled || smallest)) return ++this.crawling === 2 ? "stop" : null;
    this.crawling = 0;
    if (mean < 19.5 || this.settled) return null;
    this.first ||= mean;
    if (!smallest) { this.ratio = Math.max(this.least, this.ratio * 0.85); return "less"; }
    this.settled = true;
    if (mean < this.first * 0.85) return null;
    this.ratio = this.most; // fewer pixels did not help, for example because the phone saves power and allows only 30 frames
    return "more";
  }
}
