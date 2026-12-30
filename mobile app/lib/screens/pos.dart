import 'dart:convert';
import 'dart:math';
import 'package:flutter/material.dart';
import '../services/api.dart';

class Pos extends StatefulWidget {
  final Api api;
  final Map<String, dynamic> me;
  final VoidCallback onUnauthorized;
  const Pos({
    super.key,
    required this.api,
    required this.me,
    required this.onUnauthorized,
  });
  @override
  State<Pos> createState() => _PosState();
}

class _PosState extends State<Pos> {
  List<Map<String, dynamic>> branches = [], items = [];
  final Map<int, int> cart = {};
  int? branch;
  bool loading = true, busy = false;
  String? error, key, signature;
  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load() async {
    setState(() {
      loading = true;
      error = null;
    });
    try {
      if (widget.me['role'] == 'Owner') {
        final response = await widget.api.get('/branches');
        branches = (response['data'] as List)
            .where((b) => b['is_active'] == true)
            .map((b) => Map<String, dynamic>.from(b))
            .toList();
        branch ??= branches.isEmpty
            ? null
            : (branches.first['branch_id'] ?? branches.first['id']) as int;
      } else {
        branch = widget.me['branch_id'] as int?;
      }
      final products = <Map<String, dynamic>>[];
      var page = 1;
      while (true) {
        final r = await widget.api.get('/products', {
          'is_active': 'true',
          'page': '$page',
          'per_page': '100',
        });
        products.addAll(
          (r['data'] as List).map((x) => Map<String, dynamic>.from(x)),
        );
        if (page >= (r['pagination']['total_pages'] as num)) break;
        page++;
      }
      final next = <Map<String, dynamic>>[];
      for (final p in products) {
        final r = await widget.api.get(
          '/products/${p['product_id']}/variants',
          {'is_active': 'true', 'per_page': '100'},
        );
        for (final v in r['data'] as List) {
          next.add({
            'product_id': p['product_id'],
            'variant_id': v['variant_id'],
            'name':
                '${p['name']} · ${v['sku'] ?? v['code'] ?? v['variant_id']}',
            'price': v['selling_price'] ?? p['selling_price'],
          });
        }
      }
      if (mounted) setState(() => items = next);
    } catch (e) {
      if (e is ApiException && e.status == 401) {
        widget.onUnauthorized();
        return;
      }
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  Future<void> sell() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('تأكيد البيع'),
        content: const Text(
          'سيتم تسجيل عملية البيع وخصم الكميات من مخزون الفرع. هل تريد المتابعة؟',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('رجوع'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('تأكيد'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    final body = {
      'branch_id': branch,
      'items': items
          .where((i) => (cart[i['variant_id']] ?? 0) > 0)
          .map(
            (i) => {
              'product_id': i['product_id'],
              'product_variant_id': i['variant_id'],
              'quantity': cart[i['variant_id']],
            },
          )
          .toList(),
    };
    final current = jsonEncode(body);
    if (signature != current) {
      signature = current;
      key =
          'mobile-${DateTime.now().microsecondsSinceEpoch}-${Random.secure().nextInt(1 << 30)}';
    }
    setState(() {
      busy = true;
      error = null;
    });
    try {
      await widget.api.request(
        'POST',
        '/sales',
        body: body,
        idempotencyKey: key,
      );
      if (!mounted) return;
      setState(() {
        cart.clear();
        signature = null;
        key = null;
      });
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('تم تسجيل البيع وتحديث المخزون.')),
      );
    } catch (e) {
      if (e is ApiException && e.status == 401) {
        widget.onUnauthorized();
        return;
      }
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (loading) return const Center(child: CircularProgressIndicator());
    final total = items.fold<double>(
      0,
      (sum, i) =>
          sum +
          (double.tryParse('${i['price']}') ?? 0) *
              (cart[i['variant_id']] ?? 0),
    );
    return Column(
      children: [
        if (error != null)
          Padding(
            padding: const EdgeInsets.all(16),
            child: Text(
              error!,
              style: TextStyle(color: Theme.of(context).colorScheme.error),
            ),
          ),
        if (branch == null)
          const Padding(
            padding: EdgeInsets.all(16),
            child: Text('أنشئ فرعًا من الموقع أولًا.'),
          ),
        if (branches.isNotEmpty)
          Padding(
            padding: const EdgeInsets.all(16),
            child: DropdownButtonFormField<int>(
              initialValue: branch,
              decoration: const InputDecoration(labelText: 'الفرع'),
              items: branches
                  .map(
                    (b) => DropdownMenuItem<int>(
                      value: (b['branch_id'] ?? b['id']) as int,
                      child: Text('${b['name']}'),
                    ),
                  )
                  .toList(),
              onChanged: busy
                  ? null
                  : (v) => setState(() {
                      branch = v;
                      cart.clear();
                    }),
            ),
          ),
        Expanded(
          child: ListView(
            padding: const EdgeInsets.all(16),
            children: [
              if (items.isEmpty)
                const Text(
                  'لا توجد منتجات متاحة للبيع.',
                  textAlign: TextAlign.center,
                ),
              ...items.map((i) {
                final id = i['variant_id'] as int;
                final qty = cart[id] ?? 0;
                return Card(
                  child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Text(
                          '${i['name']}',
                          style: const TextStyle(fontWeight: FontWeight.bold),
                        ),
                        Text('${i['price']} د.أ'),
                        Row(
                          mainAxisAlignment: MainAxisAlignment.end,
                          children: [
                            IconButton(
                              onPressed: busy || qty == 0
                                  ? null
                                  : () => setState(() => cart[id] = qty - 1),
                              icon: const Icon(Icons.remove),
                            ),
                            Text('$qty'),
                            IconButton(
                              onPressed: busy
                                  ? null
                                  : () => setState(() => cart[id] = qty + 1),
                              icon: const Icon(Icons.add),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                );
              }),
            ],
          ),
        ),
        Padding(
          padding: const EdgeInsets.all(16),
          child: SizedBox(
            width: double.infinity,
            child: FilledButton(
              onPressed:
                  busy || branch == null || cart.values.every((q) => q == 0)
                  ? null
                  : sell,
              child: Text(
                busy
                    ? 'جارٍ الحفظ…'
                    : 'تأكيد البيع · ${total.toStringAsFixed(3)} د.أ',
              ),
            ),
          ),
        ),
        if (error != null)
          TextButton(
            onPressed: busy ? null : load,
            child: const Text('إعادة تحميل المنتجات'),
          ),
      ],
    );
  }
}
