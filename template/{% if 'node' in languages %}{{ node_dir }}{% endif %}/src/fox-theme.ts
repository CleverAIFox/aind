// 여우 테마의 밝기(aind#78, brand/README.md 「다크 모드를 기본으로 강제하지 않는다」). 템플릿이 관리한다.
// OS 설정(prefers-color-scheme)을 따라 <html>에 .dark를 붙이고 뗀다. fox-theme.css와 저장소의 index.css는
// .dark로 어두운 색을 고른다. <html data-theme="light"> 또는 "dark"가 있으면 OS 대신 그것을 따른다.
// 화면의 진입 파일(main.tsx)에서 한 번 불러온다: import "./fox-theme";

/** 어두운 화면이어야 하는가. data-theme이 OS 설정보다 앞선다. */
export function isDark(fixed: string | null, osDark: boolean): boolean {
	if (fixed === "dark") return true;
	if (fixed === "light") return false;
	return osDark;
}

/** 지금 설정대로 .dark를 붙이고, OS 설정이 바뀌면 다시 맞춘다. 멈추는 함수를 돌려준다. */
export function followTheme(
	root: HTMLElement = document.documentElement,
	media: MediaQueryList = window.matchMedia("(prefers-color-scheme: dark)"),
): () => void {
	const apply = () => {
		root.classList.toggle(
			"dark",
			isDark(root.getAttribute("data-theme"), media.matches),
		);
	};
	apply();
	media.addEventListener("change", apply);
	return () => media.removeEventListener("change", apply);
}

if (typeof window !== "undefined" && typeof document !== "undefined") {
	followTheme();
}
