from decimal import Decimal, InvalidOperation, ROUND_DOWN

def value_for(row, state, max_delta, *, check_period=True):
    m, info = row['meter'], row['valueSendInfo']
    if m.get('tariffCount') != 1 or m.get('type') not in ('ColdWater','HotWater') or m.get('unit') != 'METERS': raise ValueError('Only single tariff water meters supported')
    if check_period and (not info.get('isAbleToSendMeterValues') or not info.get('isInAllowedPeriod') or info.get('isValueSentForCurrentPeriod') or info.get('isAutomaticModeOnly')): raise ValueError('Submission not allowed now')
    if state is None or state.attributes.get('unit_of_measurement') not in ('m³','m3'): raise ValueError('Source must be a sensor in m³')
    try:
        v = Decimal(state.state)
        last = Decimal(str(m['lastValue']['tariff1']['value']))
        minimum = Decimal(str(m['lastValue']['tariff1'].get('minValue',last)))
        cap = Decimal(str(m['capacity']))
        if not all(x.is_finite() for x in (v,last,minimum,cap)): raise ValueError('Non-finite value')
        if v < max(last,minimum,Decimal(0)) or v > cap or v-last > Decimal(str(max_delta)): raise ValueError('Value outside safe limits')
        v = v.quantize(Decimal('0.001') if info.get('isFractionalPartRequired') else Decimal('1'),rounding=ROUND_DOWN)
        if v < max(last,minimum,Decimal(0)) or v > cap or v-last > Decimal(str(max_delta)): raise ValueError('Value outside safe limits')
    except (InvalidOperation,KeyError,TypeError) as e: raise ValueError('Invalid reading') from e
    return float(v) if info.get('isFractionalPartRequired') else int(v)
