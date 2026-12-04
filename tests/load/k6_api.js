// k6 load test (objective 11/12):   k6 run -e BASE=http://localhost:8080 tests/load/k6_api.js
import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  stages: [{ duration: '20s', target: 20 }, { duration: '40s', target: 50 }, { duration: '10s', target: 0 }],
  thresholds: { http_req_failed: ['rate<0.01'], http_req_duration: ['p(95)<500'] },
};
const BASE = __ENV.BASE || 'http://localhost:8080';

export function setup() {
  const r = http.post(`${BASE}/api/auth/login`, JSON.stringify({ username: 'dilshan', password: 'Password123!' }), { headers: { 'Content-Type': 'application/json' } });
  return { token: r.json('access_token') };
}
export default function (d) {
  const h = { headers: { Authorization: `Bearer ${d.token}` } };
  for (const p of ['/api/projects', '/api/projects/1/kanban', '/api/bugs', '/api/reports/materialized-views/sprint-burndown', '/api/projects/1/weekly-report', '/api/search?q=care&fuzzy=true']) {
    check(http.get(`${BASE}${p}`, h), { [`${p} 200`]: (r) => r.status === 200 });
  }
  sleep(1);
}
