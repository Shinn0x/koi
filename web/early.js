/* Light or dark, before anything is drawn. Without it, dark mode would start with a white flash. main.js does the rest. */
(() => { let look; try { look = JSON.parse(localStorage.getItem('koi'))?.look; } catch { /* private window */ } document.documentElement.dataset.theme = (look ? look === 'night' : matchMedia('(prefers-color-scheme:dark)').matches) ? 'dark' : 'light'; })();
