import { type ReactNode, useEffect, useState } from "react";
import "../fox-theme";
import { agree, type Me, me } from "./api";
import { GoogleButton, KakaoButton } from "./ProviderButtons";

/** 로그인 화면이 띄우는 말. 서버가 ?error=로 알려 준다. */
const ERRORS: Record<string, string> = {
	denied: "허용된 계정이 아닙니다. 운영자에게 계정 등록을 부탁하세요.",
	failed: "로그인하지 못했습니다. 다시 시도하세요.",
	limited: "시도가 너무 많아 잠시 막았습니다. 몇 분 뒤에 다시 시도하세요.",
};

/**
 * 여우 로고. 모든 권리를 보유한 파일이라 복사하지 않고 aind의 태그를 고정한 주소로 링크한다
 * (brand/README.md 「테마 위계」). 저장소의 로고로 바꿔도 된다.
 */
const LOGO =
	"https://raw.githubusercontent.com/CleverAIFox/aind/v0.9.3/brand/logo";

/** 가운데 카드 하나(여우 테마의 card 색을 쓴다). */
function Card({ title, children }: { title: string; children: ReactNode }) {
	return (
		<main className="flex min-h-svh items-center justify-center bg-background p-6 text-foreground">
			<section className="w-full max-w-sm rounded-xl border bg-card p-6 text-card-foreground shadow-sm">
				<img
					src={`${LOGO}/fox-face-light.svg`}
					alt=""
					width={40}
					height={40}
					className="mb-4 dark:hidden"
				/>
				<img
					src={`${LOGO}/fox-face-dark.svg`}
					alt=""
					width={40}
					height={40}
					className="mb-4 hidden dark:block"
				/>
				<h1 className="mb-5 text-lg font-semibold">{title}</h1>
				{children}
			</section>
		</main>
	);
}

export function LoginCard() {
	const error = new URLSearchParams(window.location.search).get("error");
	return (
		<Card title="로그인">
			{error && (
				<p role="alert" className="mb-4 text-sm text-destructive">
					{ERRORS[error] ?? ERRORS.failed}
				</p>
			)}
			<div className="flex flex-col gap-3">
				<GoogleButton />
				<KakaoButton />
			</div>
		</Card>
	);
}

export function TermsCard({
	user,
	onAgreed,
}: {
	user: Me;
	onAgreed: () => void;
}) {
	const [busy, setBusy] = useState(false);
	return (
		<Card title="약관 동의">
			<p className="mb-4 text-sm">
				{user.name}님, 계속하려면{" "}
				<a className="underline" href={user.terms.url}>
					약관(판 {user.terms.version})
				</a>
				에 동의해 주세요.
			</p>
			<button
				type="button"
				disabled={busy}
				className="w-full rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:opacity-60"
				onClick={async () => {
					setBusy(true);
					await agree();
					onAgreed();
				}}
			>
				동의하고 계속
			</button>
		</Card>
	);
}

/**
 * 로그인과 약관 동의를 마친 사람에게만 children을 보인다(aind#78).
 * 서버도 같은 것을 막는다. 이 화면은 안내일 뿐 보안 장치가 아니다.
 */
export function AuthGate({ children }: { children: (user: Me) => ReactNode }) {
	const [user, setUser] = useState<Me | null | undefined>(undefined);
	const load = () => {
		me().then(setUser, () => setUser(null));
	};
	useEffect(load, []);
	if (user === undefined) return null;
	if (user === null) return <LoginCard />;
	if (!user.terms.agreed) return <TermsCard user={user} onAgreed={load} />;
	return <>{children(user)}</>;
}
