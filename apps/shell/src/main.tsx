import { bootShell } from './boot';

const root = document.getElementById('root');
if (!root) {
  throw new Error('Elemento #root no encontrado');
}

bootShell(root, (url) => window.location.assign(url));
