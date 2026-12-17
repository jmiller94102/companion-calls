# B8 mutant: skip the mission update, so a steered goal is never marked covered.
sed -i.bak 's/^        update_mission(conn, call_id)$/        pass  # mutant: skip the mission update/' scoring/postcall.py
grep -q 'mutant: skip the mission update' scoring/postcall.py
