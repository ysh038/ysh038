// 바탕화면의 "이 컴퓨터 정보" 창에 쓸 숫자를 모아 stats.json에 적는다. build.py가 이 파일을 읽는다.
// 날짜처럼 매일 바뀌는 값은 넣지 않는다. 실제 숫자가 바뀔 때만 파일이 달라져야 커밋이 생기지 않는다.
import { readFile, writeFile } from 'node:fs/promises';

const USER = process.env.GH_USER ?? 'ysh038';
const OUT = process.env.STATS_PATH ?? 'stats.json';

const headers = {
  Accept: 'application/vnd.github+json',
  'User-Agent': 'profile-readme-stats',
  ...(process.env.GITHUB_TOKEN && { Authorization: `Bearer ${process.env.GITHUB_TOKEN}` }),
};

async function gh(path) {
  const res = await fetch(`https://api.github.com${path}`, { headers });
  if (!res.ok) throw new Error(`GET ${path} -> ${res.status}`);
  return res.json();
}

const user = await gh(`/users/${USER}`);

const repos = [];
for (let page = 1; ; page++) {
  const batch = await gh(`/users/${USER}/repos?type=owner&per_page=100&page=${page}`);
  repos.push(...batch);
  if (batch.length < 100) break;
}

// 주 사용 언어: 직접 만든(포크 아님) 공개 저장소를 대표 언어별로 센다.
const counts = new Map();
for (const r of repos) {
  if (r.fork || r.private || !r.language) continue;
  counts.set(r.language, (counts.get(r.language) ?? 0) + 1);
}
const languages = [...counts]
  .map(([name, count]) => ({ name, count }))
  .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));

const stats = {
  login: user.login,
  joined: user.created_at.slice(0, 7), // "2020-09"
  publicRepos: user.public_repos,
  languages,
};

const next = `${JSON.stringify(stats, null, 2)}\n`;
const prev = await readFile(OUT, 'utf8').catch(() => '');
if (next === prev) {
  console.log('변경 없음');
} else {
  await writeFile(OUT, next);
  console.log(`갱신: 저장소 ${stats.publicRepos}개, 언어 ${languages.length}개`);
}
