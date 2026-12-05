"""The artifact rehearsal must exercise installation, not just the setup screen."""
from pathlib import Path

import yaml


def test_install_smoke_uses_an_offline_fresh_model_cache():
    """Fresh installation must not reuse models or trigger model downloads."""
    smoke = (Path(__file__).parents[1] / 'electron/tests/packaged-smoke.mjs').read_text(encoding="utf-8")
    assert "mkdtempSync(join(tmpdir(), 'voicestudio-packaged-check-'))" in smoke
    assert "if (setup || install || existing)" in smoke
    assert "let env = { ...process.env, OMNIVOICE_ENV_FILE: resolve(profile, 'user-env') };" in smoke
    assert "HF_HUB_CACHE: join(profile, 'hf-home', 'hub')" in smoke
    assert "HF_HUB_OFFLINE: firstSound ? '0' : '1'" in smoke
    assert "TRANSFORMERS_OFFLINE: firstSound ? '0' : '1'" in smoke
    workflow = yaml.safe_load(
        (Path(__file__).parents[1] / '.github/workflows/electron-build.yml').read_text(encoding="utf-8")
    )
    for step in workflow['jobs']['package']['steps']:
        if '--install' in step.get('run', ''):
            assert '--first-sound' not in step['run']
            assert 'VOICESTUDIO_TEST_PROFILE' not in step.get('env', {})
