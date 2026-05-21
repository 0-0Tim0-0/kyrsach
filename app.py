from flask import Flask, render_template, request, jsonify, session
import json
import copy

app = Flask(__name__)
app.secret_key = 'memento_secret_key_2024'

# ============================================================
# ПАТТЕРН MEMENTO
# ============================================================

class ProductMemento:
    """Снимок — хранит состояние списка товаров"""
    def __init__(self, state, description=""):
        self._state = copy.deepcopy(state)
        self._description = description

    def get_state(self):
        return copy.deepcopy(self._state)

    def get_description(self):
        return self._description


class ProductOriginator:
    """Создатель — управляет товарами и создаёт снимки"""
    def __init__(self, initial_state=None):
        self._products = initial_state if initial_state else []

    def get_products(self):
        return self._products

    def set_products(self, products):
        self._products = products

    def add_product(self, product):
        self._products.append(product)

    def remove_product(self, index):
        if 0 <= index < len(self._products):
            self._products.pop(index)

    def update_product(self, index, product):
        if 0 <= index < len(self._products):
            self._products[index] = product

    def save(self, description=""):
        """Создать снимок текущего состояния"""
        return ProductMemento(self._products, description)

    def restore(self, memento: ProductMemento):
        """Восстановить состояние из снимка"""
        self._products = memento.get_state()


class ProductCaretaker:
    """Опекун — хранит историю снимков"""
    def __init__(self):
        self._history = []
        self._redo_stack = []

    def save(self, originator: ProductOriginator, description=""):
        memento = originator.save(description)
        self._history.append(memento)
        self._redo_stack.clear()  # Очищаем redo при новом действии

    def undo(self, originator: ProductOriginator):
        if len(self._history) <= 1:
            return False
        redo_memento = originator.save("redo state")
        self._redo_stack.append(redo_memento)
        self._history.pop()
        originator.restore(self._history[-1])
        return True

    def redo(self, originator: ProductOriginator):
        if not self._redo_stack:
            return False
        memento = self._redo_stack.pop()
        self._history.append(originator.save("before redo"))
        originator.restore(memento)
        return True

    def get_history(self):
        return [m.get_description() for m in self._history]

    def can_undo(self):
        return len(self._history) > 1

    def can_redo(self):
        return len(self._redo_stack) > 0

    def to_dict(self):
        return {
            'history': [{'description': m.get_description(), 'state': m.get_state()} for m in self._history],
            'redo_stack': [{'description': m.get_description(), 'state': m.get_state()} for m in self._redo_stack],
        }

    def from_dict(self, data):
        self._history = [ProductMemento(item['state'], item['description']) for item in data.get('history', [])]
        self._redo_stack = [ProductMemento(item['state'], item['description']) for item in data.get('redo_stack', [])]


# ============================================================
# Вспомогательные функции для хранения состояния в сессии
# ============================================================

def get_originator_and_caretaker():
    caretaker = ProductCaretaker()
    originator = ProductOriginator()

    if 'caretaker_data' in session:
        caretaker.from_dict(session['caretaker_data'])
        if caretaker._history:
            originator.restore(caretaker._history[-1])
    else:
        caretaker.save(originator, "Начальное состояние")

    return originator, caretaker

def save_state(originator, caretaker):
    session['caretaker_data'] = caretaker.to_dict()
    session.modified = True


# ============================================================
# МАРШРУТЫ
# ============================================================

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/state', methods=['GET'])
def get_state():
    originator, caretaker = get_originator_and_caretaker()
    return jsonify({
        'products': originator.get_products(),
        'history': caretaker.get_history(),
        'can_undo': caretaker.can_undo(),
        'can_redo': caretaker.can_redo(),
    })

@app.route('/api/product', methods=['POST'])
def add_product():
    data = request.json
    originator, caretaker = get_originator_and_caretaker()

    product = {
        'name': data.get('name', ''),
        'price': float(data.get('price', 0)),
        'category': data.get('category', ''),
        'quantity': int(data.get('quantity', 0)),
    }
    originator.add_product(product)
    caretaker.save(originator, f"Добавлен товар: {product['name']}")
    save_state(originator, caretaker)

    return jsonify({'success': True, 'products': originator.get_products()})

@app.route('/api/product/<int:index>', methods=['DELETE'])
def delete_product(index):
    originator, caretaker = get_originator_and_caretaker()
    products = originator.get_products()
    if 0 <= index < len(products):
        name = products[index]['name']
        originator.remove_product(index)
        caretaker.save(originator, f"Удалён товар: {name}")
        save_state(originator, caretaker)
        return jsonify({'success': True, 'products': originator.get_products()})
    return jsonify({'success': False, 'error': 'Товар не найден'}), 404

@app.route('/api/product/<int:index>', methods=['PUT'])
def update_product(index):
    data = request.json
    originator, caretaker = get_originator_and_caretaker()
    product = {
        'name': data.get('name', ''),
        'price': float(data.get('price', 0)),
        'category': data.get('category', ''),
        'quantity': int(data.get('quantity', 0)),
    }
    originator.update_product(index, product)
    caretaker.save(originator, f"Изменён товар: {product['name']}")
    save_state(originator, caretaker)
    return jsonify({'success': True, 'products': originator.get_products()})

@app.route('/api/undo', methods=['POST'])
def undo():
    originator, caretaker = get_originator_and_caretaker()
    success = caretaker.undo(originator)
    save_state(originator, caretaker)
    return jsonify({
        'success': success,
        'products': originator.get_products(),
        'history': caretaker.get_history(),
        'can_undo': caretaker.can_undo(),
        'can_redo': caretaker.can_redo(),
    })

@app.route('/api/redo', methods=['POST'])
def redo():
    originator, caretaker = get_originator_and_caretaker()
    success = caretaker.redo(originator)
    save_state(originator, caretaker)
    return jsonify({
        'success': success,
        'products': originator.get_products(),
        'history': caretaker.get_history(),
        'can_undo': caretaker.can_undo(),
        'can_redo': caretaker.can_redo(),
    })

@app.route('/api/reset', methods=['POST'])
def reset():
    session.clear()
    return jsonify({'success': True})

if __name__ == '__main__':
    app.run(debug=True)
