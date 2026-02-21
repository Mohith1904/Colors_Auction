from flask import Flask, render_template, request, redirect, jsonify
import math
import copy

app = Flask(__name__)
app.secret_key = 'auction_secret_2024'

# ════════════════════════════════════════════════════════════
#  AUCTION MODEL (No player-count limit, budget-only constraint)
# ════════════════════════════════════════════════════════════

class AuctionBidModel:
    def __init__(self, players_pool, num_teams=4, budget=60,
                 min_bid=1, my_team_id=0):
        self.num_teams = num_teams
        self.min_bid = min_bid
        self.my_team_id = my_team_id
        self.initial_budget = budget
        self.remaining_players = dict(
            sorted(players_pool.items(), key=lambda x: -x[1])
        )
        self.teams = []
        for i in range(num_teams):
            self.teams.append({
                'id': i, 'name': f'Captain {i+1}',
                'budget': budget, 'points': 0,
                'player_count': 0, 'players': {}
            })
        self.history = []
        self.pick_log = []

    def set_team_names(self, names):
        for i, name in enumerate(names):
            if i < len(self.teams):
                self.teams[i]['name'] = name

    # ── Market calculations ──

    def _total_remaining_budget(self):
        return sum(t['budget'] for t in self.teams if t['budget'] >= self.min_bid)

    def _total_remaining_points(self):
        return sum(self.remaining_players.values())

    def _market_rate(self):
        total_b = self._total_remaining_budget()
        total_p = self._total_remaining_points()
        return total_b / total_p if total_p > 0 else 0

    def _fair_value(self, player_pts):
        return player_pts * self._market_rate()

    def _competition_ceiling(self):
        opp = {}
        for t in self.teams:
            if t['id'] != self.my_team_id and t['budget'] > 0:
                opp[t['name']] = t['budget']
        if not opp:
            return self.min_bid, opp
        # Increment by min_bid unit (1 cr floor) so ceiling scales with bid unit
        increment = self.min_bid if self.min_bid > 0 else 1
        return max(opp.values()) + increment, opp

    def _scarcity_premium(self, player_pts):
        if not self.remaining_players:
            return 1.0
        avg = sum(self.remaining_players.values()) / len(self.remaining_players)
        if avg == 0:
            return 1.0
        r = player_pts / avg
        if r >= 2.5:   return 1.40
        elif r >= 1.8: return 1.25
        elif r >= 1.3: return 1.10
        elif r >= 0.7: return 1.00
        elif r >= 0.4: return 0.85
        else:          return 0.70

    def _standing_adjustment(self):
        me = self.teams[self.my_team_id]
        pts = [t['points'] for t in self.teams]
        avg = sum(pts) / len(pts)
        if avg == 0 and me['points'] == 0: return 1.0
        if me['points'] == 0 and avg > 0:  return 1.20
        if me['points'] == 0:              return 1.0
        return max(0.85, min(1.25, avg / me['points']))

    def _opportunity_cost(self, player_pts, price):
        rate = self._market_rate()
        return player_pts - (price / rate) if rate > 0 else player_pts

    # ── Recommendation ──

    def get_recommendation(self, player_name):
        if player_name not in self.remaining_players:
            return None
        me = self.teams[self.my_team_id]
        # Only block recommendation if budget is truly negative (should never happen)
        # Budget=0 is still valid when min_bid=0 (free picks allowed)
        if me['budget'] < 0:
            return None

        pts = self.remaining_players[player_name]
        budget = me['budget']
        ceiling, opp_budgets = self._competition_ceiling()
        rate = self._market_rate()
        fv = self._fair_value(pts)
        scarcity = self._scarcity_premium(pts)
        standing = self._standing_adjustment()
        strategic = fv * scarcity * standing

        # min_bid floor of 0 means we can recommend 0 (free pick)
        rec = max(self.min_bid, round(min(budget, ceiling, strategic)))
        rec = min(rec, int(budget))

        opp = self._opportunity_cost(pts, rec)
        left = budget - rec
        future = left / rate if rate > 0 else 0

        # What-if
        what_if = []
        test_prices = sorted(set([
            self.min_bid,
            max(self.min_bid, round(fv * 0.5)),
            max(self.min_bid, round(fv * 0.75)),
            max(self.min_bid, round(fv)),
            rec,
            min(int(budget), rec + 5),
            min(int(budget), max(self.min_bid, round(fv * 1.5))),
        ]))
        for p in test_prices:
            if p > budget: continue
            lo = budget - p
            fu = lo / rate if rate > 0 else 0
            to = me['points'] + pts + fu
            oc = self._opportunity_cost(pts, p)
            what_if.append({
                'price': p, 'pts': pts, 'leftover': round(lo, 1),
                'future_pts': round(fu, 1), 'total': round(to, 1),
                'net_value': round(oc, 1), 'is_recommended': p == rec
            })

        return {
            'player_name': player_name, 'player_pts': pts,
            'my_budget': budget, 'my_points': me['points'],
            'my_players': me['player_count'],
            'market_rate': round(rate, 2),
            'fair_value': round(fv, 1),
            'scarcity': scarcity,
            'scarcity_label': 'Elite' if scarcity > 1.2 else
                              'Above Avg' if scarcity > 1 else
                              'Average' if scarcity == 1 else 'Below Avg',
            'standing': round(standing, 2),
            'standing_label': 'Aggressive' if standing > 1 else
                              'Conservative' if standing < 1 else 'Neutral',
            'ceiling': ceiling, 'recommended': rec,
            'opp_cost': round(opp, 1),
            'remaining_after': round(left, 1),
            'future_pts': round(future, 1),
            'what_if': what_if,
            'opponents': [
                {'name': t['name'], 'budget': t['budget'],
                 'points': t['points'], 'players': t['player_count']}
                for t in self.teams if t['id'] != self.my_team_id
            ]
        }

    # ── Pick ──

    def do_pick(self, player_name, team_id, price):
        if player_name not in self.remaining_players:
            return False, "Player not found"
        if team_id < 0 or team_id >= len(self.teams):
            return False, "Invalid team"
        # Allow price=0 (free/unclaimed picks); only reject negative prices
        if price < 0:
            return False, "Price cannot be negative"

        t = self.teams[team_id]
        if price > t['budget']:
            return False, f"{t['name']} only has {t['budget']}cr left"

        self.history.append({
            'remaining_players': dict(self.remaining_players),
            'teams': copy.deepcopy(self.teams),
            'pick_log': list(self.pick_log)
        })

        pts = self.remaining_players[player_name]
        rate = self._market_rate()
        fv = pts * rate if rate > 0 else 0

        t['budget'] -= price
        t['points'] += pts
        t['player_count'] += 1
        t['players'][player_name] = {'pts': pts, 'paid': price}
        del self.remaining_players[player_name]

        # Determine verdict based on fair value
        if rate == 0:
            # At end of auction when no points left, can't judge fairly
            verdict = 'good'
        elif price <= fv * 0.8:
            verdict = 'steal'
        elif price <= fv:
            verdict = 'good'
        elif price <= fv * 1.2:
            verdict = 'slight_over'
        else:
            verdict = 'overpaid'

        log_entry = {
            'player': player_name, 'team': t['name'],
            'team_id': team_id, 'price': price,
            'pts': pts, 'fair_value': round(fv, 1),
            'verdict': verdict,
            'is_me': team_id == self.my_team_id
        }
        self.pick_log.append(log_entry)

        return True, log_entry

    def undo_last(self):
        if not self.history:
            return False
        state = self.history.pop()
        self.remaining_players = state['remaining_players']
        self.teams = state['teams']
        self.pick_log = state['pick_log']
        return True

    # ── State / Dashboard ──

    def get_state(self):
        rate = self._market_rate()
        teams_data = []
        for t in sorted(self.teams, key=lambda x: -x['points']):
            bp = t['budget'] / rate if rate > 0 else 0
            teams_data.append({
                'id': t['id'], 'name': t['name'],
                'budget': t['budget'], 'points': t['points'],
                'player_count': t['player_count'],
                'players': t['players'],
                'buying_power': round(bp, 1),
                'projected': round(t['points'] + bp, 1),
                'is_me': t['id'] == self.my_team_id
            })
        players_data = []
        for name, pts in self.remaining_players.items():
            fv = pts * rate if rate > 0 else 0
            players_data.append({
                'name': name, 'pts': pts,
                'fair_value': round(fv, 1)
            })
        return {
            'teams': teams_data,
            'remaining_players': players_data,
            'market_rate': round(rate, 2),
            'total_remaining_pts': self._total_remaining_points(),
            'total_remaining_budget': round(self._total_remaining_budget(), 1),
            'remaining_count': len(self.remaining_players),
            'pick_log': self.pick_log,
            'initial_budget': self.initial_budget,
            'my_team_id': self.my_team_id
        }

    def get_all_recommendations(self):
        me = self.teams[self.my_team_id]
        rate = self._market_rate()
        recs = []
        for name, pts in self.remaining_players.items():
            fv = pts * rate if rate > 0 else 0
            scarcity = self._scarcity_premium(pts)
            standing = self._standing_adjustment()
            ceiling, _ = self._competition_ceiling()
            strat = fv * scarcity * standing
            rec = max(self.min_bid, round(min(me['budget'], ceiling, strat)))
            rec = min(rec, int(me['budget']))
            oc = self._opportunity_cost(pts, rec)
            recs.append({
                'name': name, 'pts': pts,
                'fair_value': round(fv, 1),
                'max_bid': rec, 'net_value': round(oc, 1)
            })
        recs.sort(key=lambda x: -x['pts'])
        return recs

    def get_budget_plan(self):
        me = self.teams[self.my_team_id]
        rate = self._market_rate()
        budget = me['budget']
        players = []
        for name, pts in self.remaining_players.items():
            fv = max(self.min_bid, round(pts * rate))
            # Efficiency = points gained per cr spent at minimum bid vs fair value.
            # A player is more efficient if their pts-to-fair-value ratio is high
            # relative to what you must pay (min_bid floor has real impact here).
            min_cost = max(self.min_bid, fv)
            eff = pts / min_cost if min_cost > 0 else 0
            players.append({
                'name': name, 'pts': pts,
                'fv': fv, 'eff': round(eff, 3)
            })
        # Sort by pts descending as primary (best players first),
        # break ties by efficiency (most pts-per-cr first).
        players.sort(key=lambda x: (-x['pts'], -x['eff']))
        rem = budget
        total = me['points']
        plan = []
        for p in players:
            cost = max(self.min_bid, p['fv'])
            if cost <= rem:
                rem -= cost
                total += p['pts']
                plan.append({**p, 'running_budget': round(rem, 1)})
        return {
            'budget': budget, 'current_points': me['points'],
            'plan': plan, 'projected_pts': round(total, 1),
            'budget_used': round(budget - rem, 1),
            'budget_remaining': round(rem, 1),
            'player_count': len(plan)
        }


# ════════════════════════════════════════════════════════════
#  FLASK ROUTES
# ════════════════════════════════════════════════════════════

auction = None

@app.route('/')
def index():
    return render_template('setup.html')

@app.route('/create', methods=['POST'])
def create():
    global auction
    data = request.json
    players = {}
    for p in data['players']:
        nm = p['name'].strip()
        if nm and p['points'] > 0:
            players[nm] = p['points']
    auction = AuctionBidModel(
        players_pool=players,
        num_teams=data.get('num_teams', 4),
        budget=data.get('budget', 60),
        min_bid=data.get('min_bid', 1),
        my_team_id=data.get('my_team_id', 0)
    )
    if 'team_names' in data:
        auction.set_team_names(data['team_names'])
    return jsonify({'success': True})

@app.route('/auction')
def auction_page():
    if auction is None:
        return redirect('/')
    return render_template('auction.html')

@app.route('/api/state')
def api_state():
    if auction is None:
        return jsonify({'error': 'No auction'}), 400
    return jsonify(auction.get_state())

@app.route('/api/recommend/<player_name>')
def api_recommend(player_name):
    if auction is None:
        return jsonify({'error': 'No auction'}), 400
    rec = auction.get_recommendation(player_name)
    if rec is None:
        return jsonify({'error': 'Player not found'}), 404
    return jsonify(rec)

@app.route('/api/recommend_all')
def api_recommend_all():
    if auction is None:
        return jsonify({'error': 'No auction'}), 400
    return jsonify(auction.get_all_recommendations())

@app.route('/api/pick', methods=['POST'])
def api_pick():
    if auction is None:
        return jsonify({'error': 'No auction'}), 400
    data = request.json
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    player = data.get('player', '').strip()
    team_id = data.get('team_id')
    price = data.get('price')
    if not player:
        return jsonify({'error': 'Player name is required'}), 400
    if team_id is None:
        return jsonify({'error': 'team_id is required'}), 400
    if price is None:
        return jsonify({'error': 'price is required'}), 400
    try:
        team_id = int(team_id)
        price = float(price)
    except (TypeError, ValueError):
        return jsonify({'error': 'Invalid team_id or price'}), 400
    if price < 0:
        return jsonify({'error': 'Price cannot be negative'}), 400
    ok, result = auction.do_pick(player, team_id, price)
    if ok:
        return jsonify(result)
    return jsonify({'error': result}), 400

@app.route('/api/undo', methods=['POST'])
def api_undo():
    if auction is None:
        return jsonify({'error': 'No auction'}), 400
    if auction.undo_last():
        return jsonify({'success': True})
    return jsonify({'error': 'Nothing to undo'}), 400

@app.route('/api/budget_plan')
def api_budget_plan():
    if auction is None:
        return jsonify({'error': 'No auction'}), 400
    return jsonify(auction.get_budget_plan())

@app.route('/reset')
def reset():
    global auction
    auction = None
    return redirect('/')


if __name__ == '__main__':
    app.run(debug=True, port=5000)