/* A little nature: leaves and soft lines of wind. Where they are and how they move is in style.css. Each leaf is l1, l2, …
   The moving part is a plain box around the picture: that is half the work for the computer of moving the picture itself. */
const LEAF = n => `<i class="leaf l${n}"><svg viewBox="0 0 40 24"><path d="M2 12C10 1 26 0 38 10C28 23 12 24 2 12Z"/><path d="M4 12C14 11 24 10 34 10.500"/></svg></i>`;
const WIND = n => `<i class="wind w${n}"><svg viewBox="0 0 220 40"><path d="M4 26C50 8 92 34 140 20C168 12 178 2 166 2C156 2 156 14 170 16"/><path d="M52 36C84 26 112 38 146 32"/></svg></i>`;
export const nature = (leaves, winds) => Array.from({ length:leaves }, (x, i) => LEAF(i + 1)).join('') + Array.from({ length:winds }, (x, i) => WIND(i + 1)).join('');
