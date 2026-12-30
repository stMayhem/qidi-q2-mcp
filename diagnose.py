"""Report the local device schema. Showing readings requires an explicit flag."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import server

def shape(value, depth=0):
    if depth>6:
        return '...'
    if isinstance(value,dict):
        return {k:shape(v,depth+1) for k,v in list(value.items())[:80]
                if re.fullmatch('[a-zA-Z0-9_]{1,48}',k)}
    if isinstance(value,list):
        return [shape(v,depth+1) for v in value[:1]]
    return type(value).__name__

def diagnose(show_values=False):
    try:
        server.load_config()
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    schema = Path(os.getenv('QIDI_SCHEMA', 'q2-schema.json')).expanduser()
    try:
        server.status()
        objects=server.get('/printer/objects/list')['objects']
    except Exception as exc:
        print('Статус недоступен:',type(exc).__name__)
        return 1
    print('Статус получен')
    report={'objects':[k for k in objects if re.fullmatch('[a-zA-Z0-9_]{1,48}',k)
                       and re.search('box|multi_color|ams|mmu',k,re.I)]}
    for key in ('box_extras','multi_color_controller'):
        try:
            report[key]=shape(server.query([key]))
        except Exception as exc:
            report[key]=type(exc).__name__
    print('Объекты Box:',report['objects'])
    try:
        result=server.box()
        boxes=result['boxes']
        report['box_result']=shape(result)
        report['known_slots']=sum(slot['inserted'] is not None for b in boxes for slot in b['slots'])
        if show_values:
            for b in boxes:
                print('Box',b['number'],'температура',b.get('temperature',b.get('aht20_temp')),
                      'влажность',b.get('humidity',b.get('aht20_humidity')))
                for slot in b['slots']:
                    print(slot['position'],slot.get('state',slot['inserted']),
                          slot.get('filament_str') or slot.get('material_id',''),
                          slot.get('color_rgb_str') or slot.get('color_id',''))
        print('Боксов:',len(boxes),'слотов с известным состоянием:',report['known_slots'])
    except Exception as exc:
        print('Box не подтверждён:',type(exc).__name__)
    try:
        schema.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    except OSError:
        print('Не удалось записать схему. Проверьте QIDI_SCHEMA.', file=sys.stderr)
        return 1
    return 0

if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--show-values', action='store_true', help='Показать локальные показания Box')
    sys.exit(diagnose(parser.parse_args().show_values))
