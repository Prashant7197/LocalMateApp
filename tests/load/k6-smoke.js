import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  scenarios: {
    steady: {
      executor: 'ramping-vus',
      stages: [
        { duration: '30s', target: 25 },
        { duration: '60s', target: 25 },
        { duration: '15s', target: 0 },
      ],
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<500', 'p(99)<1000'],
  },
};
const base = __ENV.BASE_URL || 'http://localhost:18000';
export default function () {
  check(http.get(`${base}/health/ready`), { ready: (r) => r.status === 200 });
  check(http.get(`${base}/api/v1/places/search?query=market&limit=10`), {
    bounded: (r) => [200, 401, 422].includes(r.status),
  });
  sleep(0.2);
}
