/**
 * Post-build script: obfuscates Electron main process files (main.js, preload.cjs, python-bridge.js)
 * using javascript-obfuscator. Run after `tsc -p tsconfig.electron.json`.
 */
import JavaScriptObfuscator from 'javascript-obfuscator';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const distDir = path.join(__dirname, '..', 'dist-electron');

const options = {
  compact: true,
  controlFlowFlattening: true,
  controlFlowFlatteningThreshold: 0.5,
  deadCodeInjection: false,
  identifierNamesGenerator: 'hexadecimal',
  selfDefending: false,
  stringArray: true,
  stringArrayEncoding: ['rc4'],
  stringArrayThreshold: 0.75,
  target: 'node',
  transformObjectKeys: true,
  unicodeEscapeSequence: false,
};

const files = ['main.js', 'python-bridge.js', 'preload.cjs'];

for (const file of files) {
  const filePath = path.join(distDir, file);
  if (!fs.existsSync(filePath)) {
    console.warn(`  Skipped (not found): ${file}`);
    continue;
  }
  const code = fs.readFileSync(filePath, 'utf-8');
  const result = JavaScriptObfuscator.obfuscate(code, options);
  fs.writeFileSync(filePath, result.getObfuscatedCode());
  console.log(`  Obfuscated: ${file}`);
}

console.log('Electron main process obfuscation complete.');
