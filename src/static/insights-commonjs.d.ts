// The same script runs in a browser and via require() in the Node tests.
declare const module: { exports: typeof WinInsights } | undefined;
