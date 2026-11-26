-- Запускайте в учебной базе с данными seed.sql.
-- COMMIT сохраняет повышение цен VV-0005 и VV-0006 на 10%.

BEGIN;

SELECT 'Исходные цены' AS step, inventory_code, sale_price
FROM public.copies
WHERE inventory_code IN ('VV-0005', 'VV-0006')
ORDER BY inventory_code;

CALL public.adjust_copy_prices(ARRAY['VV-0005', 'VV-0006'], 10);
SAVEPOINT before_extra_discount;

CALL public.adjust_copy_prices(ARRAY['VV-0006'], -20);

SELECT 'После дополнительной скидки' AS step, inventory_code, sale_price
FROM public.copies
WHERE inventory_code IN ('VV-0005', 'VV-0006')
ORDER BY inventory_code;

ROLLBACK TO SAVEPOINT before_extra_discount;
RELEASE SAVEPOINT before_extra_discount;

SELECT 'После отката к точке сохранения' AS step, inventory_code, sale_price
FROM public.copies
WHERE inventory_code IN ('VV-0005', 'VV-0006')
ORDER BY inventory_code;

COMMIT;

BEGIN;

CALL public.adjust_copy_prices(ARRAY['VV-0005', 'VV-0006'], -15);

SELECT 'Перед полным откатом' AS step, inventory_code, sale_price
FROM public.copies
WHERE inventory_code IN ('VV-0005', 'VV-0006')
ORDER BY inventory_code;

ROLLBACK;

SELECT 'Итоговые цены' AS step, inventory_code, sale_price
FROM public.copies
WHERE inventory_code IN ('VV-0005', 'VV-0006')
ORDER BY inventory_code;
