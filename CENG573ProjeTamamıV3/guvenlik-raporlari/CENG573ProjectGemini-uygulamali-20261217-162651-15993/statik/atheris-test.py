import ast, os, sys, math
from decimal import Decimal, InvalidOperation
import atheris

path = os.path.join(os.environ['NEXA_REPO'], 'RestAPI/app_2/app.py')
tree = ast.parse(open(path, encoding='utf-8').read(), filename=path)
names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
if {'parse_price', 'parse_stock_quantity'} <= names:
    selected = ('parse_price', 'parse_stock_quantity')
elif {'validate_price_value', 'validate_stock_value'} <= names:
    selected = ('validate_price_value', 'validate_stock_value')
elif 'validate' in names:
    selected = ('validate',)
else:
    raise SystemExit('Desteklenen dogrulama fonksiyonu bulunamadi')
nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in selected]
module = ast.Module(body=nodes, type_ignores=[])
ns = {'Decimal': Decimal, 'InvalidOperation': InvalidOperation, 'math': math, 'MAX_PRICE': Decimal('1000000000.00'), 'MAX_STOCK': 1000000000}
exec(compile(module, path, 'exec'), ns)
for name in selected:
    atheris.instrument_func(ns[name])

@atheris.instrument_func
def test(data):
    value = data.decode('utf-8', errors='replace')
    if selected == ('validate',):
        provider = atheris.FuzzedDataProvider(data)
        number = provider.ConsumeIntInRange(0, 1000000001)
        candidate = number if provider.ConsumeBool() else value
        result, error = ns['validate']({'name': 'test', 'price': candidate, 'stock_quantity': candidate}, True)
        if error is None:
            assert result['price'] >= 0 and result['stock_quantity'] >= 0
    else:
        price, error = ns[selected[0]](value)
        if error is None:
            assert price is not None and 0 <= price <= 1000000000
        stock, error = ns[selected[1]](value)
        if error is None:
            assert isinstance(stock, int) and 0 <= stock <= 1000000000

atheris.Setup(sys.argv, test)
atheris.Fuzz()
