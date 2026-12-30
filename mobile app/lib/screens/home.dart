import 'package:flutter/material.dart';
import '../services/api.dart';
import 'pos.dart';

class HomeScreen extends StatefulWidget {
  final Api api;
  final Map<String, dynamic> me;
  final VoidCallback onLogout;
  const HomeScreen({
    super.key,
    required this.api,
    required this.me,
    required this.onLogout,
  });
  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  int tab = 0;
  final titles = ['لوحة التحكم', 'المنتجات', 'المبيعات', 'الحساب'];
  void open(String title, Widget page) => Navigator.of(context).push(
    MaterialPageRoute<void>(
      builder: (_) => Scaffold(
        appBar: AppBar(title: Text(title)),
        body: page,
      ),
    ),
  );
  @override
  Widget build(BuildContext context) {
    final manager = widget.me['role'] != 'Employee';
    return Scaffold(
      appBar: AppBar(title: Text(titles[tab])),
      floatingActionButton: tab == 2
          ? FloatingActionButton.extended(
              onPressed: () => open(
                'نقطة البيع',
                Pos(
                  api: widget.api,
                  me: widget.me,
                  onUnauthorized: widget.onLogout,
                ),
              ),
              icon: const Icon(Icons.add_shopping_cart),
              label: const Text('عملية بيع'),
            )
          : null,
      drawer: Drawer(
        child: SafeArea(
          child: ListView(
            children: [
              DrawerHeader(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Image.asset(
                      'assets/branchwise-icon.png',
                      height: 54,
                      semanticLabel: 'BranchWise',
                    ),
                    SizedBox(height: 12),
                    Text(
                      'BranchWise',
                      style: TextStyle(
                        fontSize: 26,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    Text('إدارة فروعك من مكان واحد'),
                  ],
                ),
              ),
              if (widget.me['role'] == 'Owner')
                ListTile(
                  leading: const Icon(Icons.store_outlined),
                  title: const Text('الفروع'),
                  onTap: () {
                    Navigator.pop(context);
                    open(
                      'الفروع',
                      Records(
                        api: widget.api,
                        path: '/branches',
                        onUnauthorized: widget.onLogout,
                      ),
                    );
                  },
                ),
              if (manager) ...[
                ListTile(
                  leading: const Icon(Icons.local_shipping_outlined),
                  title: const Text('الموردون'),
                  onTap: () {
                    Navigator.pop(context);
                    open(
                      'الموردون',
                      Records(
                        api: widget.api,
                        path: '/suppliers',
                        onUnauthorized: widget.onLogout,
                      ),
                    );
                  },
                ),
                ListTile(
                  leading: const Icon(Icons.receipt_long_outlined),
                  title: const Text('طلبات الشراء'),
                  onTap: () {
                    Navigator.pop(context);
                    open(
                      'طلبات الشراء',
                      Records(
                        api: widget.api,
                        path: '/purchase-orders',
                        onUnauthorized: widget.onLogout,
                      ),
                    );
                  },
                ),
                ListTile(
                  leading: const Icon(Icons.bar_chart),
                  title: const Text('التقارير'),
                  onTap: () {
                    Navigator.pop(context);
                    open(
                      'التقارير',
                      Reports(api: widget.api, onUnauthorized: widget.onLogout),
                    );
                  },
                ),
                ListTile(
                  leading: const Icon(Icons.auto_awesome_outlined),
                  title: const Text('المساعد الذكي'),
                  onTap: () {
                    Navigator.pop(context);
                    open(
                      'المساعد الذكي',
                      Assistant(
                        api: widget.api,
                        onUnauthorized: widget.onLogout,
                      ),
                    );
                  },
                ),
              ],
            ],
          ),
        ),
      ),
      body: SafeArea(
        child: switch (tab) {
          0 => Dashboard(
            api: widget.api,
            me: widget.me,
            onUnauthorized: widget.onLogout,
          ),
          1 => Records(
            api: widget.api,
            path: '/products',
            onUnauthorized: widget.onLogout,
            searchable: true,
          ),
          2 => Records(
            api: widget.api,
            path: '/sales',
            onUnauthorized: widget.onLogout,
          ),
          _ => ListView(
            padding: const EdgeInsets.all(20),
            children: [
              const CircleAvatar(
                radius: 36,
                child: Icon(Icons.person_outline, size: 38),
              ),
              const SizedBox(height: 16),
              Text(
                '${widget.me['name']}',
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.headlineSmall,
              ),
              ListTile(
                title: const Text('البريد الإلكتروني'),
                subtitle: Text('${widget.me['email']}'),
              ),
              ListTile(
                title: const Text('الصلاحية'),
                subtitle: Text('${widget.me['role']}'),
              ),
              const SizedBox(height: 20),
              OutlinedButton.icon(
                onPressed: () async {
                  try {
                    await widget.api.post('/auth/logout', {});
                    widget.onLogout();
                  } catch (e) {
                    if (context.mounted) {
                      ScaffoldMessenger.of(
                        context,
                      ).showSnackBar(SnackBar(content: Text(e.toString())));
                    }
                  }
                },
                icon: const Icon(Icons.logout),
                label: const Text('تسجيل الخروج'),
              ),
            ],
          ),
        },
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: tab,
        onDestinationSelected: (i) => setState(() => tab = i),
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.dashboard_outlined),
            label: 'الرئيسية',
          ),
          NavigationDestination(
            icon: Icon(Icons.inventory_2_outlined),
            label: 'المنتجات',
          ),
          NavigationDestination(
            icon: Icon(Icons.receipt_long_outlined),
            label: 'المبيعات',
          ),
          NavigationDestination(
            icon: Icon(Icons.person_outline),
            label: 'حسابي',
          ),
        ],
      ),
    );
  }
}

class RemoteData extends StatefulWidget {
  final Future<dynamic> Function() load;
  final Widget Function(dynamic) builder;
  final VoidCallback onUnauthorized;
  const RemoteData({
    super.key,
    required this.load,
    required this.builder,
    required this.onUnauthorized,
  });
  @override
  State<RemoteData> createState() => _RemoteDataState();
}

class _RemoteDataState extends State<RemoteData> {
  late Future<dynamic> future;
  @override
  void initState() {
    super.initState();
    refresh();
  }

  Future<void> refresh() async {
    final next = widget.load();
    setState(() => future = next);
    try {
      await next;
    } catch (e) {
      if (e is ApiException && e.status == 401 && mounted) {
        widget.onUnauthorized();
      }
    }
  }

  @override
  Widget build(BuildContext context) => FutureBuilder(
    future: future,
    builder: (context, snapshot) {
      if (snapshot.connectionState != ConnectionState.done) {
        return const Center(child: CircularProgressIndicator());
      }
      if (snapshot.hasError) {
        return Center(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.cloud_off_outlined, size: 44),
                const SizedBox(height: 12),
                Text('${snapshot.error}', textAlign: TextAlign.center),
                const SizedBox(height: 16),
                FilledButton(
                  onPressed: refresh,
                  child: const Text('إعادة المحاولة'),
                ),
              ],
            ),
          ),
        );
      }
      return RefreshIndicator(
        onRefresh: refresh,
        child: widget.builder(snapshot.data),
      );
    },
  );
}

class Dashboard extends StatelessWidget {
  final Api api;
  final Map<String, dynamic> me;
  final VoidCallback onUnauthorized;
  const Dashboard({
    super.key,
    required this.api,
    required this.me,
    required this.onUnauthorized,
  });
  @override
  Widget build(BuildContext context) => RemoteData(
    load: () => api.get('/dashboard'),
    onUnauthorized: onUnauthorized,
    builder: (response) {
      final d = response['data'] as Map;
      final metrics = <(String, String, IconData)>[
        if (d.containsKey('sales_value'))
          ('المبيعات · د.أ', '${d['sales_value']}', Icons.payments_outlined),
        ('عمليات البيع', '${d['sale_count']}', Icons.receipt_outlined),
        (
          'الوحدات المتاحة',
          '${d['available_units']}',
          Icons.inventory_2_outlined,
        ),
        ('مخزون منخفض', '${d['low_stock_count']}', Icons.warning_amber),
        (
          'نفد المخزون',
          '${d['out_of_stock_count']}',
          Icons.remove_shopping_cart_outlined,
        ),
      ];
      return ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.all(20),
        children: [
          Text(
            'مرحبًا، ${me['name']}',
            style: Theme.of(context).textTheme.headlineSmall,
          ),
          const SizedBox(height: 6),
          const Text('نظرة عامة على نشاطك'),
          const SizedBox(height: 24),
          ...metrics.map(
            (m) => Card(
              child: ListTile(
                contentPadding: const EdgeInsets.all(16),
                leading: CircleAvatar(child: Icon(m.$3)),
                title: Text(m.$1),
                trailing: Text(
                  m.$2,
                  style: const TextStyle(
                    fontSize: 22,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
            ),
          ),
          const SizedBox(height: 16),
          Text(
            'الفترة: ${d['start_date']} — ${d['end_date']}',
            style: Theme.of(context).textTheme.bodySmall,
          ),
          const SizedBox(height: 10),
          const Text('اسحب للأسفل لتحديث البيانات'),
        ],
      );
    },
  );
}

class Records extends StatefulWidget {
  final Api api;
  final String path;
  final VoidCallback onUnauthorized;
  final bool searchable;
  const Records({
    super.key,
    required this.api,
    required this.path,
    required this.onUnauthorized,
    this.searchable = false,
  });
  @override
  State<Records> createState() => _RecordsState();
}

class _RecordsState extends State<Records> {
  String search = '';
  int page = 1;
  @override
  Widget build(BuildContext context) => Column(
    children: [
      if (widget.searchable)
        Padding(
          padding: const EdgeInsets.all(16),
          child: TextField(
            decoration: const InputDecoration(
              hintText: 'ابحث بالاسم أو SKU ثم اضغط بحث',
              prefixIcon: Icon(Icons.search),
            ),
            textInputAction: TextInputAction.search,
            onSubmitted: (s) => setState(() {
              search = s.trim();
              page = 1;
            }),
          ),
        ),
      Expanded(
        child: RemoteData(
          key: ValueKey('${widget.path}:$search:$page'),
          onUnauthorized: widget.onUnauthorized,
          load: () => widget.api.get(widget.path, {
            'page': '$page',
            'per_page': '20',
            if (search.isNotEmpty) 'q': search,
          }),
          builder: (response) {
            final rows = response['data'] as List;
            final pagination = response['pagination'] as Map?;
            return ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.all(16),
              children: [
                if (rows.isEmpty)
                  const Padding(
                    padding: EdgeInsets.all(32),
                    child: Text(
                      'لا توجد بيانات حاليًا.',
                      textAlign: TextAlign.center,
                    ),
                  ),
                ...rows.map(
                  (r) => RecordCard(data: Map<String, dynamic>.from(r)),
                ),
                if (pagination != null)
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      TextButton(
                        onPressed: page > 1
                            ? () => setState(() => page--)
                            : null,
                        child: const Text('السابق'),
                      ),
                      Text('صفحة $page'),
                      TextButton(
                        onPressed: page < (pagination['total_pages'] as num)
                            ? () => setState(() => page++)
                            : null,
                        child: const Text('التالي'),
                      ),
                    ],
                  ),
              ],
            );
          },
        ),
      ),
    ],
  );
}

const labels = {
  'name': 'الاسم',
  'sku': 'SKU',
  'product_code': 'رمز المنتج',
  'selling_price': 'سعر البيع',
  'cost_price': 'التكلفة',
  'is_active': 'نشط',
  'phone': 'الهاتف',
  'address': 'العنوان',
  'email': 'البريد',
  'status': 'الحالة',
  'sale_reference': 'مرجع البيع',
  'total': 'الإجمالي',
  'total_amount': 'الإجمالي',
  'branch_name': 'الفرع',
  'sale_date': 'التاريخ',
  'sale_count': 'عمليات البيع',
  'gross_sales_jod': 'إجمالي المبيعات · د.أ',
  'product_name': 'المنتج',
  'available_qty': 'المتاح',
  'stock_status': 'المخزون',
  'purchase_reference': 'مرجع الشراء',
  'expected_total_cost': 'التكلفة المتوقعة',
};

class RecordCard extends StatelessWidget {
  final Map<String, dynamic> data;
  const RecordCard({super.key, required this.data});
  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            '${data['name'] ?? data['product_name'] ?? data['branch_name'] ?? data['sale_reference'] ?? data['purchase_reference'] ?? 'سجل'}',
            style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
          ),
          ...data.entries
              .where(
                (e) =>
                    labels.containsKey(e.key) &&
                    e.value != null &&
                    e.key != 'name',
              )
              .map(
                (e) => Padding(
                  padding: const EdgeInsets.only(top: 6),
                  child: Text(
                    '${labels[e.key]}: ${e.value is bool ? (e.value == true ? 'نعم' : 'لا') : e.value}',
                  ),
                ),
              ),
        ],
      ),
    ),
  );
}

class Reports extends StatefulWidget {
  final Api api;
  final VoidCallback onUnauthorized;
  const Reports({super.key, required this.api, required this.onUnauthorized});
  @override
  State<Reports> createState() => _ReportsState();
}

class _ReportsState extends State<Reports> {
  String kind = 'sales';
  @override
  Widget build(BuildContext context) => Column(
    children: [
      Padding(
        padding: const EdgeInsets.all(16),
        child: DropdownButtonFormField<String>(
          initialValue: kind,
          decoration: const InputDecoration(labelText: 'تقرير آخر 30 يومًا'),
          items: const [
            DropdownMenuItem(value: 'sales', child: Text('المبيعات')),
            DropdownMenuItem(value: 'inventory', child: Text('المخزون')),
            DropdownMenuItem(value: 'branches', child: Text('الفروع')),
          ],
          onChanged: (v) {
            if (v != null) setState(() => kind = v);
          },
        ),
      ),
      Expanded(
        child: RemoteData(
          key: ValueKey(kind),
          load: () => widget.api.get('/reports/details', {'kind': kind}),
          onUnauthorized: widget.onUnauthorized,
          builder: (r) {
            final rows = r['data']['rows'] as List;
            return ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.all(16),
              children: [
                if (rows.isEmpty)
                  const Text(
                    'لا توجد بيانات لهذه الفترة.',
                    textAlign: TextAlign.center,
                  ),
                ...rows.map(
                  (row) => RecordCard(data: Map<String, dynamic>.from(row)),
                ),
              ],
            );
          },
        ),
      ),
    ],
  );
}

class Assistant extends StatefulWidget {
  final Api api;
  final VoidCallback onUnauthorized;
  const Assistant({super.key, required this.api, required this.onUnauthorized});
  @override
  State<Assistant> createState() => _AssistantState();
}

class _AssistantState extends State<Assistant> {
  final input = TextEditingController();
  final scroll = ScrollController();
  final messages = <(String, bool)>[
    ('مرحبًا! اسأل عن ملخص المبيعات والمخزون حسب صلاحيات حسابك.', false),
  ];
  bool busy = false;
  @override
  void dispose() {
    input.dispose();
    scroll.dispose();
    super.dispose();
  }

  void bottom() => WidgetsBinding.instance.addPostFrameCallback((_) {
    if (scroll.hasClients) {
      scroll.animateTo(
        scroll.position.maxScrollExtent,
        duration: const Duration(milliseconds: 200),
        curve: Curves.easeOut,
      );
    }
  });
  Future<void> send() async {
    final question = input.text.trim();
    if (question.isEmpty || busy) return;
    setState(() {
      busy = true;
      input.clear();
      messages.add((question, true));
    });
    bottom();
    try {
      final result = await widget.api.post('/ai/assistant', {
        'question': question,
      });
      if (mounted) {
        setState(() => messages.add(('${result['data']['answer']}', false)));
      }
    } catch (e) {
      if (e is ApiException && e.status == 401) {
        widget.onUnauthorized();
        return;
      }
      if (mounted) {
        setState(
          () => messages.add((
            e is ApiException && e.status == 503
                ? 'خدمة Gemini غير متاحة حاليًا. حاول لاحقًا.'
                : e.toString(),
            false,
          )),
        );
      }
    } finally {
      if (mounted) {
        setState(() => busy = false);
        bottom();
      }
    }
  }

  @override
  Widget build(BuildContext context) => Column(
    children: [
      Expanded(
        child: ListView(
          controller: scroll,
          padding: const EdgeInsets.all(16),
          children: messages
              .map(
                (m) => Align(
                  alignment: m.$2
                      ? Alignment.centerRight
                      : Alignment.centerLeft,
                  child: Container(
                    constraints: const BoxConstraints(maxWidth: 360),
                    margin: const EdgeInsets.only(bottom: 12),
                    padding: const EdgeInsets.all(16),
                    decoration: BoxDecoration(
                      color: m.$2 ? const Color(0xFFDCEDEA) : Colors.white,
                      borderRadius: BorderRadius.circular(16),
                    ),
                    child: SelectableText(m.$1),
                  ),
                ),
              )
              .toList(),
        ),
      ),
      if (busy) const LinearProgressIndicator(),
      Padding(
        padding: const EdgeInsets.all(16),
        child: Row(
          children: [
            Expanded(
              child: TextField(
                controller: input,
                maxLength: 1000,
                minLines: 1,
                maxLines: 4,
                decoration: const InputDecoration(
                  hintText: 'اكتب سؤالك…',
                  counterText: '',
                ),
              ),
            ),
            const SizedBox(width: 8),
            IconButton.filled(
              onPressed: busy ? null : send,
              tooltip: 'إرسال',
              icon: const Icon(Icons.send),
            ),
          ],
        ),
      ),
    ],
  );
}
