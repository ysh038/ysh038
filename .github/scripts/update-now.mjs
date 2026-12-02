// README의 <!-- NOW:START --> ~ <!-- NOW:END --> 사이를 "최근 손댄 공개 저장소" 목록으로 바꾼다.
// 규칙: 공개 + 직접 만든(포크 아님) + description이 있는 저장소만 나온다.
//       목록에 띄우기 싫은 저장소는 description을 비워 두거나 EXCLUDE에 넣으면 된다.
import { readFile, writeFile } from 'node:fs/promises';

const USER = process.env.GH_USER ?? 'ysh038';
const README = process.env.README_PATH ?? 'README.md';
const MAX = 5;
const WINDOW_DAYS = 30;
const EXCLUDE = new Set([USER]);
// 저장소 이름과 다르게 표시할 이름. 링크는 저장소 주소 그대로다.
const DISPLAY_NAME = { greenhouse: 'agent-greenhouse' };

const headers = {
  Accept: 'application/vnd.github+json',
  'User-Agent': 'profile-readme-now',
  ...(process.env.GITHUB_TOKEN && { Authorization: `Bearer ${process.env.GITHUB_TOKEN}` }),
};

async function gh(path, { allow404 = false } = {}) {
  const res = await fetch(`https://api.github.com${path}`, { headers });
  if (allow404 && res.status === 404) return null;
  if (!res.ok) throw new Error(`GET ${path} -> ${res.status}`);
  return res.json();
}

const DAY = 86_400_000;
const fmt = (iso) => {
  const d = new Date(iso);
  return `${d.getUTCMonth() + 1}월 ${d.getUTCDate()}일`;
};

const repos = (await gh(`/users/${USER}/repos?type=owner&sort=pushed&per_page=50`))
  .filter((r) => !r.fork && !r.private && !r.archived && r.description && !EXCLUDE.has(r.name))
  .filter((r) => Date.now() - Date.parse(r.pushed_at) < WINDOW_DAYS * DAY)
  .slice(0, MAX);

const lines = await Promise.all(
  repos.map(async (r) => {
    let meta = fmt(r.pushed_at);
    const rel = await gh(`/repos/${USER}/${r.name}/releases/latest`, { allow404: true });
    if (rel && Date.now() - Date.parse(rel.published_at) < WINDOW_DAYS * DAY) {
      meta += ` · [${rel.tag_name}](${rel.html_url})`;
    }
    return `[${DISPLAY_NAME[r.name] ?? r.name}](${r.html_url}) <sub>${meta}</sub>`;
  }),
);

const body = lines.length ? lines.join('\n\n') : '최근 30일 동안 공개 저장소 활동이 없습니다.';
const md = await readFile(README, 'utf8');
const next = md.replace(
  /<!-- NOW:START -->[\s\S]*?<!-- NOW:END -->/,
  `<!-- NOW:START -->\n${body}\n<!-- NOW:END -->`,
);
if (next === md) {
  console.log('변경 없음');
} else {
  await writeFile(README, next);
  console.log(`갱신: ${lines.length}개 저장소`);
}
