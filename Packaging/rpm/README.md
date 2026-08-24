# Packaged extension

`chromium-widevine.crx` is the Chrome Web Store-signed version of this
repository's extension. It is intentionally included in the source archive so
the RPM and a browser's first extension installation do not need to contact the
Chrome Web Store.

- Extension ID: `mkgjnlllemldgamnbcgemcecicgmeaid`
- Extension version: `1.0.8`
- SHA-256: `d818523ce1928ebd797a4b0afb7caea9d63fbf5496e7eeb6052e332911d3741a`
- Store page: <https://chromewebstore.google.com/detail/chromium-widevine/mkgjnlllemldgamnbcgemcecicgmeaid>

The Web Store adds `update_url` and `_metadata/verified_contents.json` when it
signs the source in `extension/`. Keep the CRX, the version in
`mkgjnlllemldgamnbcgemcecicgmeaid.json`, and the packaged extension tests in
sync when publishing a new extension version.
