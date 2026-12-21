// Result file of one run. It copies selected aggregates only: k6 also hands over `setup_data`,
// which holds session cookies (R11).
export const TREND_STATS = ['count', 'avg', 'min', 'med', 'p(95)', 'max'];

function metric({ type, values }) {
  if (type === 'rate') return { tasa: values.rate, n: values.passes + values.fails };
  return {
    n: values.count, media: values.avg, min: values.min,
    p50: values.med, p95: values['p(95)'], max: values.max,
  };
}

const ignored = /^(data_|vus|iteration|checks|group|http_req_(blocked|connecting|sending|receiving|tls))|\{/;

export function report(script, run, data, now, directory) {
  const metrics = {};
  for (const [name, value] of Object.entries(data.metrics)) {
    if (!ignored.test(name) && (value.type === 'trend' || value.type === 'rate')) {
      metrics[name] = metric(value);
    }
  }
  const stamp = now.toISOString().replace(/[:.]/g, '-');
  const label = [script, run.factor, `vus${run.vus}`, stamp].filter(Boolean).join('-');
  const json = JSON.stringify(
    { script, fecha: now.toISOString(), ...run, unidad: 'ms', metricas: metrics }, null, 2);
  const text = Object.entries(metrics)
    .map(([name, value]) => `${name}: ${JSON.stringify(value)}`).join('\n');
  return { files: { [`${directory}/k6-${label}.json`]: `${json}\n` }, text: `${text}\n` };
}
