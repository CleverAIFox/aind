import { useEffect, useState } from "react";
import { type AuthEvent, events } from "./api";

/** 기록 종류를 사람이 읽는 말로. */
const KINDS: Record<AuthEvent["kind"], string> = {
	login: "로그인",
	denied: "거절(허용 목록에 없음)",
	failed: "실패",
	logout: "로그아웃",
	expired: "시간이 지나 끊김",
	revoked: "허용 목록에서 빠져 끊김",
	limited: "시도가 많아 막힘",
};

/**
 * 본인의 최근 로그인 기록(aind#78, ASVS V16.2.1). 모르는 곳에서 들어온 기록이 있으면 운영자에게 알린다.
 * 설정 화면 등에 놓는다: <LoginHistory />
 */
export function LoginHistory() {
	const [rows, setRows] = useState<AuthEvent[] | null>(null);
	const [error, setError] = useState<string | null>(null);
	useEffect(() => {
		events().then(setRows, (e: Error) => setError(e.message));
	}, []);
	if (error)
		return (
			<p role="alert" className="text-sm text-destructive">
				{error}
			</p>
		);
	if (rows === null) return null;
	if (rows.length === 0)
		return <p className="text-sm text-muted-foreground">기록이 없습니다.</p>;
	return (
		<table className="w-full text-sm">
			<caption className="mb-2 text-left font-semibold">
				최근 로그인 기록
			</caption>
			<thead className="text-left text-muted-foreground">
				<tr>
					<th className="py-1 pr-3 font-medium">언제</th>
					<th className="py-1 pr-3 font-medium">무엇</th>
					<th className="py-1 pr-3 font-medium">어디서</th>
					<th className="py-1 font-medium">브라우저</th>
				</tr>
			</thead>
			<tbody>
				{rows.map((r) => (
					<tr key={`${r.at}-${r.kind}`} className="border-t">
						<td className="py-1 pr-3 whitespace-nowrap">
							{new Date(r.at).toLocaleString("ko-KR")}
						</td>
						<td className="py-1 pr-3">{KINDS[r.kind] ?? r.kind}</td>
						<td className="py-1 pr-3">{r.ip ?? "-"}</td>
						<td className="py-1 break-all text-muted-foreground">
							{r.agent ?? "-"}
						</td>
					</tr>
				))}
			</tbody>
		</table>
	);
}
