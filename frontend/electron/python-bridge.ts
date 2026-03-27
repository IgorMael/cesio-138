import { spawn, ChildProcess } from 'child_process';
import { EventEmitter } from 'events';
import * as path from 'path';
import * as fs from 'fs';
import * as readline from 'readline';
import { fileURLToPath } from 'url';

export class PythonBridge extends EventEmitter {
  private process: ChildProcess | null = null;
  private projectRoot: string;
  private dataDir: string;
  private rl: readline.Interface | null = null;

  constructor(projectRoot: string, dataDir: string) {
    super();
    this.projectRoot = projectRoot;
    this.dataDir = dataDir;
  }

  private findPython(): string {
    const isWin = process.platform === 'win32';

    // 1. Check for bundled PyInstaller binary (production)
    const bundledBin = isWin ? 'cesio-backend.exe' : 'cesio-backend';
    const bundledPath = path.join(this.projectRoot, 'bin', bundledBin);
    if (fs.existsSync(bundledPath)) {
      return bundledPath;
    }

    // 2. Check for project venv (development)
    if (isWin) {
      const venvWin = path.join(this.projectRoot, 'venv', 'Scripts', 'python.exe');
      if (fs.existsSync(venvWin)) return venvWin;
    } else {
      const venvPython = path.join(this.projectRoot, 'venv', 'bin', 'python3');
      if (fs.existsSync(venvPython)) return venvPython;
      const venvPython2 = path.join(this.projectRoot, 'venv', 'bin', 'python');
      if (fs.existsSync(venvPython2)) return venvPython2;
    }

    return isWin ? 'python' : 'python3';
  }

  start() {
    const pythonPath = this.findPython();
    const isBundled = pythonPath.includes('cesio-backend');
    const args = isBundled ? ['--ipc'] : ['-m', 'backend.main', '--ipc'];
    console.log(`[cesio:bridge] Starting backend: ${pythonPath} ${args.join(' ')}`);
    console.log(`[cesio:bridge] Working dir: ${this.projectRoot}`);
    this.emit('status', 'starting');

    this.process = spawn(pythonPath, args, {
      cwd: this.projectRoot,
      stdio: ['pipe', 'pipe', 'pipe'],
      env: { ...process.env, CESIO_DATA_DIR: this.dataDir },
    });

    if (!this.process.stdout || !this.process.stdin) {
      this.emit('error', 'Failed to spawn Python process');
      this.emit('status', 'disconnected');
      return;
    }

    this.rl = readline.createInterface({ input: this.process.stdout });

    this.rl.on('line', (line: string) => {
      try {
        const data = JSON.parse(line);
        console.log('[gdown:bridge] Python event:', data.event, data.id || '');
        if (data.event === 'ready') {
          this.emit('status', 'connected');
        }
        this.emit('event', data);
      } catch {
        console.log('[gdown:bridge] Python non-JSON:', line);
      }
    });

    this.process.stderr?.on('data', (data: Buffer) => {
      const msg = data.toString().trim();
      if (msg) {
        console.error('[gdown:bridge] Python stderr:', msg);
        this.emit('error', msg);
      }
    });

    this.process.on('exit', (code) => {
      this.emit('status', 'disconnected');
      if (code !== 0 && code !== null) {
        this.emit('error', `Python process exited with code ${code}`);
        // Auto-restart after a brief delay
        setTimeout(() => this.start(), 2000);
      }
    });

    this.process.on('error', (err) => {
      this.emit('status', 'disconnected');
      this.emit('error', `Failed to start Python: ${err.message}`);
    });
  }

  send(command: Record<string, unknown>) {
    if (this.process?.stdin?.writable) {
      console.log('[gdown:bridge] Sending to Python:', command.cmd, command.id || '');
      this.process.stdin.write(JSON.stringify(command) + '\n');
    } else {
      console.error('[gdown:bridge] Cannot send — Python process stdin not writable');
    }
  }

  stop() {
    this.rl?.close();
    this.rl = null;
    if (this.process) {
      this.process.kill();
      this.process = null;
    }
    this.emit('status', 'disconnected');
  }
}
