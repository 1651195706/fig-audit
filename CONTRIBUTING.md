# Contributing / 参与贡献

Run from the checkout with Python 3.9 or later. Keep production code and tests standard-library only. The HTTP tests use temporary IPv4 loopback ports and release them on exit. No browser is required.

在项目根目录使用 Python 3.9 或更高版本。生产代码和测试都仅使用标准库。HTTP 测试临时绑定 IPv4 回环地址，结束后释放端口，无需启动浏览器。

```sh
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
python3 -m unittest discover -s tests -v
python3 -m fig_audit demo --out-dir demo_out
python3 -m fig_audit preflight --input demo_out/fixtures/R0 --out-dir preflight_out
```

## Changes / 变更要求

1. Describe the failing workflow and expected evidence. Add a small synthetic regression case. Never attach unpublished figures, real license PDFs, credentials, identifying paths or private links.
   说明失败场景和预期证据，补充最小合成测试。请勿上传未发表图件、真实凭证、密钥、可识别路径或私密链接。
2. Preserve exact license versions, multi-panel coverage and unknown fields. Distinguish extracted hints from author declarations. No automatic rights decisions, AI detection or fuzzy pairing.
   保留精确许可版本、多面板覆盖和未知项，区分提取线索与作者声明。避免自动授权判断、AI 鉴定和模糊配对。
3. For policy changes, give an official URL, review date, affected region, plan and use case. Update bilingual copy and test affected and unaffected cases.
   政策变更须附官方原文、核对日期、地区、档位与用途。同步双语说明并测试正反例。
4. Report the Python version, commands, outcomes and untested areas. Keep the UI loopback-only and close test servers even on errors.
   记录 Python 版本、命令、结果和未测范围。界面仅允许回环访问，异常时也须关闭测试服务。

Contributions to the software follow the [MIT license](LICENSE). Assets and publication rights remain subject to their own terms.
代码遵循 [MIT 许可](LICENSE)，素材及发表权仍受各自条款约束。
