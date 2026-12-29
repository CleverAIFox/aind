// 인증 스타터의 화면 쪽(aind#78). 이 폴더는 템플릿이 소유한다.
// 브라우저는 세션 쿠키(HttpOnly)만 가진다. 토큰을 읽거나 저장하지 않는다.

export type Me = {
	name: string;
	provider: string;
	terms: { version: string; url: string; agreed: boolean };
};

/** 로그인한 사람. 로그인 전이면 null. */
export async function me(): Promise<Me | null> {
	const res = await fetch("/api/auth/me", { credentials: "same-origin" });
	if (res.status === 401) return null;
	if (!res.ok) throw new Error(`로그인 상태를 읽지 못했습니다(${res.status})`);
	return (await res.json()) as Me;
}

/** CSRF 머리: 서버가 준 XSRF-TOKEN 쿠키를 X-XSRF-TOKEN 머리로 돌려보낸다(Spring Security SPA). */
function csrfHeader(): Record<string, string> {
	const token = document.cookie
		.split("; ")
		.find((c) => c.startsWith("XSRF-TOKEN="))
		?.slice("XSRF-TOKEN=".length);
	return token ? { "X-XSRF-TOKEN": decodeURIComponent(token) } : {};
}

/** 서버에 상태를 바꾸는 요청을 보낸다(CSRF 머리를 붙인다). */
export async function send(path: string): Promise<Response> {
	return fetch(path, {
		method: "POST",
		credentials: "same-origin",
		headers: csrfHeader(),
	});
}

/** 지금 판의 약관에 동의한다. */
export async function agree(): Promise<void> {
	const res = await send("/api/auth/terms");
	if (!res.ok) throw new Error(`동의를 남기지 못했습니다(${res.status})`);
}

/** 로그아웃: 서버가 세션을 지운다. */
export async function logout(): Promise<void> {
	await send("/api/auth/logout");
	window.location.assign("/");
}
