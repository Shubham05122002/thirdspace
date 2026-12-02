import http from 'k6/http';
import { check, sleep } from 'k6';
import { Rate, Trend } from 'k6/metrics';

const errors = new Rate('request_errors');
const profileDuration = new Trend('profile_duration', true);
const feedDuration = new Trend('feed_duration', true);

export const options = {
  scenarios: {
    authenticated_readers: {
      executor: 'constant-vus',
      vus: Number(__ENV.VUS || 5),
      duration: __ENV.DURATION || '30s',
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.02'],
    http_req_duration: ['p(95)<1500'],
    request_errors: ['rate<0.02'],
    profile_duration: ['p(95)<1500'],
    feed_duration: ['p(95)<2000'],
  },
};

const base = (__ENV.API_BASE_URL || '').replace(/\/$/, '');
const token = __ENV.FIREBASE_ID_TOKEN;

export function setup() {
  if (!base || !token) {
    throw new Error('Set API_BASE_URL and FIREBASE_ID_TOKEN. Use a dedicated test account/token.');
  }
}

export default function () {
  const headers = { Authorization: `Bearer ${token}` };

  const profile = http.get(`${base}/me/profile`, { headers, tags: { endpoint: 'profile' } });
  profileDuration.add(profile.timings.duration);
  const profileOk = check(profile, {
    'profile returns 200': (r) => r.status === 200,
    'profile response is JSON': (r) => (r.headers['Content-Type'] || '').includes('application/json'),
  });
  errors.add(!profileOk);

  const feed = http.get(`${base}/posts?scope=everyone&limit=20`, {
    headers,
    tags: { endpoint: 'feed' },
  });
  feedDuration.add(feed.timings.duration);
  const feedOk = check(feed, {
    'feed returns 200': (r) => r.status === 200,
    'feed has a posts array': (r) => {
      try { return Array.isArray(r.json('posts')); } catch { return false; }
    },
  });
  errors.add(!feedOk);

  const notifications = http.get(`${base}/me/notifications`, {
    headers,
    tags: { endpoint: 'notifications' },
  });
  const notificationsOk = check(notifications, {
    'notifications returns 200': (r) => r.status === 200,
    'notifications has an array': (r) => {
      try { return Array.isArray(r.json('notifications')); } catch { return false; }
    },
  });
  errors.add(!notificationsOk);

  sleep(1);
}
