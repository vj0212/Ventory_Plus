from datetime import datetime
from copy import deepcopy
from ventory.catalog import MENU_BY_ID
from ventory.contracts import contract_summary, validate_payload
from ventory.generators import PayloadFactory

T0 = datetime(2026, 3, 2, 10, 30)

def test_contracts_accept_generated_payloads_and_reject_bad_values():
    f = PayloadFactory(seed=1)
    pos = f.pos_transaction(T0, [(MENU_BY_ID["poke_bowl"], 0.0)])
    iot = f.scale_reading(T0, "salmon", 5.0)
    assert validate_payload("pos_transaction", pos) == []
    assert validate_payload("iot_scale_reading", iot) == []
    assert len(contract_summary()) == 2

    bad = deepcopy(pos)
    bad["lines"][0]["qty"] = 0
    assert validate_payload("pos_transaction", bad)
    bad_iot = deepcopy(iot)
    bad_iot["temperature_c"] = 99
    assert validate_payload("iot_scale_reading", bad_iot)
