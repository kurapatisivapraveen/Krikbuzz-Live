// Keep the FastAPI docs usable when a campus or office network blocks CDNs.
import { copyFileSync, mkdirSync } from 'node:fs';
mkdirSync('dist/swagger', { recursive: true });
for (const name of ['swagger-ui-bundle.js', 'swagger-ui.css', 'favicon-32x32.png',
  'LICENSE', 'NOTICE', 'swagger-ui-bundle.js.LICENSE.txt']) {
  copyFileSync('node_modules/swagger-ui-dist/' + name, 'dist/swagger/' + name);
}
