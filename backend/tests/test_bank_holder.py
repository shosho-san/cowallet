from app.routers.bank import _holder_key, _holder_tag


def test_holder_tags_use_only_explicit_cardholder_marker():
    aliases = {_holder_key("Camille Exemple"): "cam"}
    assert _holder_tag("CARTE 123456 CB CAFE CBLM EXÉMPLE CAMILLE", aliases) == "cam"
    assert _holder_tag("VIR SEPA CAMILLE EXEMPLE", aliases) is None
    assert _holder_tag("CB CAFE CBLM AUTRE NOM", aliases) is None
