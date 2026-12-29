/* Browser-native Web Serial monitor for GRBL-style status reporting.
 * This first increment is deliberately read-only: it sends only the real-time
 * '?' status query and never streams G-code or issues motion commands.
 */
function parseCoordinates(value) {
  if (!value) return null;
  const numbers = String(value).split(',').map(Number);
  if (numbers.length < 3 || numbers.slice(0, 3).some(number => !Number.isFinite(number))) return null;
  return { x: numbers[0], y: numbers[1], z: numbers[2], a: Number.isFinite(numbers[3]) ? numbers[3] : 0 };
}

export function parseGrblStatusLine(line) {
  const raw = String(line || '').trim();
  if (!raw.startsWith('<') || !raw.endsWith('>')) return null;
  const fields = raw.slice(1, -1).split('|');
  const state = fields.shift() || 'Unknown';
  const values = {};
  for (const field of fields) {
    const separator = field.indexOf(':');
    if (separator < 0) continue;
    values[field.slice(0, separator)] = field.slice(separator + 1);
  }
  const machinePosition = parseCoordinates(values.MPos);
  const workOffset = parseCoordinates(values.WCO);
  let workPosition = parseCoordinates(values.WPos);
  if (!workPosition && machinePosition && workOffset) {
    workPosition = {
      x: machinePosition.x - workOffset.x,
      y: machinePosition.y - workOffset.y,
      z: machinePosition.z - workOffset.z,
      a: machinePosition.a - workOffset.a
    };
  }
  const fs = (values.FS || values.F || '').split(',').map(Number);
  return {
    type: 'telemetry',
    state,
    machinePosition,
    workPosition,
    workOffset,
    feedRate: Number.isFinite(fs[0]) ? fs[0] : null,
    spindleRpm: Number.isFinite(fs[1]) ? fs[1] : null,
    pins: values.Pn || '',
    raw
  };
}

export class WebSerialMonitor {
  constructor(onEvent = () => {}) {
    this.onEvent = onEvent;
    this.port = null;
    this.reader = null;
    this.writer = null;
    this.pollTimer = null;
    this.readTask = null;
    this.connected = false;
    this.lastTelemetry = null;
  }

  getAvailability() {
    if (!globalThis.isSecureContext) return { available: false, reason: 'Web Serial requires HTTPS or localhost.' };
    if (!('serial' in navigator)) return { available: false, reason: 'This browser does not expose the Web Serial API.' };
    return { available: true, reason: 'Web Serial is available in this browser.' };
  }

  emit(event) {
    try { this.onEvent(event); } catch (error) { console.error('[Web Serial monitor]', error); }
  }

  async connect(baudRate = 115200) {
    const availability = this.getAvailability();
    if (!availability.available) throw new Error(availability.reason);
    if (this.connected) return;
    this.port = await navigator.serial.requestPort();
    await this.port.open({
      baudRate: Number(baudRate) || 115200,
      dataBits: 8,
      stopBits: 1,
      parity: 'none',
      bufferSize: 256
    });
    if (!this.port.readable || !this.port.writable) throw new Error('The selected serial port does not expose readable and writable streams.');
    this.reader = this.port.readable.getReader();
    this.writer = this.port.writable.getWriter();
    this.connected = true;
    this.emit({ type: 'connected', baudRate: Number(baudRate) || 115200 });
    this.readTask = this.readLoop();
    this.pollTimer = window.setInterval(() => {
      this.requestStatus().catch(error => this.emit({ type: 'error', message: error.message || String(error) }));
    }, 250);
    await this.requestStatus();
  }

  async requestStatus() {
    if (!this.connected || !this.writer) return;
    // GRBL real-time '?' status query. No motion or G-code is transmitted.
    await this.writer.write(Uint8Array.of(0x3f));
  }

  async readLoop() {
    const decoder = new TextDecoder();
    let buffer = '';
    try {
      while (this.connected && this.reader) {
        const { value, done } = await this.reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let newline;
        while ((newline = buffer.indexOf('\n')) >= 0) {
          const line = buffer.slice(0, newline).replace(/\r$/, '');
          buffer = buffer.slice(newline + 1);
          this.handleLine(line);
        }
        if (buffer.length > 8192) buffer = buffer.slice(-2048);
      }
    } catch (error) {
      if (this.connected) this.emit({ type: 'error', message: error.message || String(error) });
    }
  }

  handleLine(line) {
    if (!line) return;
    const telemetry = parseGrblStatusLine(line);
    if (telemetry) {
      this.lastTelemetry = telemetry;
      this.emit(telemetry);
      return;
    }
    if (/^ALARM:/i.test(line)) this.emit({ type: 'alarm', message: line });
    else if (/^error:/i.test(line)) this.emit({ type: 'controller-error', message: line });
    else if (/^ok$/i.test(line)) this.emit({ type: 'ack', message: 'Controller acknowledged a query or prior command.' });
    else this.emit({ type: 'message', message: line });
  }

  async disconnect() {
    this.connected = false;
    if (this.pollTimer) window.clearInterval(this.pollTimer);
    this.pollTimer = null;
    try { await this.reader?.cancel(); } catch {}
    try { this.reader?.releaseLock(); } catch {}
    try { this.writer?.releaseLock(); } catch {}
    this.reader = null;
    this.writer = null;
    try { await this.port?.close(); } catch {}
    this.port = null;
    this.emit({ type: 'disconnected' });
  }
}
