"""tools/baixar_driver.py: verificações de hash e de arquitetura (sem rede)."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import struct
import sys
import zipfile
from pathlib import Path

import pytest

_CAMINHO = Path(__file__).resolve().parents[2] / "tools" / "baixar_driver.py"
_spec = importlib.util.spec_from_file_location("baixar_driver", _CAMINHO)
assert _spec and _spec.loader
bd = importlib.util.module_from_spec(_spec)
sys.modules["baixar_driver"] = bd
_spec.loader.exec_module(bd)


def _pe(maquina: int) -> bytes:
    """Cabeçalho PE mínimo com o tipo de máquina pedido."""
    dados = bytearray(0x100)
    dados[:2] = b"MZ"
    struct.pack_into("<I", dados, 0x3C, 0x80)
    dados[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<H", dados, 0x84, maquina)
    return bytes(dados)


def _zip(arquivos: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for nome, conteudo in arquivos.items():
            z.writestr(nome, conteudo)
    return buf.getvalue()


def test_arquitetura_pe() -> None:
    assert bd.arquitetura_pe(_pe(0x8664)) == 0x8664
    assert bd.arquitetura_pe(_pe(0x14C)) == 0x14C
    assert bd.arquitetura_pe(b"nao e um exe") is None


def test_extrai_somente_x64_e_troca_a_pasta(tmp_path: Path) -> None:
    destino = tmp_path / "driver"
    destino.mkdir()
    (destino / "velho.dll").write_bytes(b"x")
    pacote = _zip(
        {
            "x64/rtlsdr.dll": _pe(0x8664),
            "x64/rtl_test.exe": _pe(0x8664),
            "x64/rtlsdr.lib": b"lib",
            "x86/rtlsdr.dll": _pe(0x14C),
        }
    )
    arquivos = bd.extrair(pacote, destino)
    assert arquivos == ["rtl_test.exe", "rtlsdr.dll"]
    assert sorted(p.name for p in destino.iterdir()) == ["rtl_test.exe", "rtlsdr.dll"]
    assert not any(p.name.endswith((".novo", ".antigo")) for p in tmp_path.iterdir())


def test_recusa_dll_32_bits(tmp_path: Path) -> None:
    pacote = _zip({"x64/rtlsdr.dll": _pe(0x14C)})
    with pytest.raises(bd.FalhaDriver, match="não é x64"):
        bd.extrair(pacote, tmp_path / "driver")


def test_recusa_hash_diferente(tmp_path: Path) -> None:
    versao = bd.Versao("teste", "0" * 64, "")
    pacote = _zip({"x64/rtlsdr.dll": _pe(0x8664)})
    with pytest.raises(bd.FalhaDriver, match="SHA-256"):
        bd.instalar(versao, tmp_path / "driver", pacote)


def test_instala_com_hash_certo(tmp_path: Path) -> None:
    pacote = _zip({"x64/rtlsdr.dll": _pe(0x8664)})
    versao = bd.Versao("teste", hashlib.sha256(pacote).hexdigest(), "")
    bd.instalar(versao, tmp_path / "driver", pacote)
    assert (tmp_path / "driver" / "rtlsdr.dll").is_file()
    assert "teste" in (tmp_path / "driver" / "VERSAO.txt").read_text(encoding="utf-8")


def test_arquivo_desconhecido_falha(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    falso = tmp_path / "Release.zip"
    falso.write_bytes(b"qualquer coisa")
    assert bd.principal(["--arquivo", str(falso), "--destino", str(tmp_path / "d")]) == 1
    assert "nenhuma versão conhecida" in capsys.readouterr().err
