"""Strict source-proven ItemBaseInfo/Outfit and inventory notification wire.

No ownership, persistence, use/effect, reward or grant policy. Dates are the
canonical writer's format1/raw64 only; no clock/expiry meaning is inferred.
Other ItemBaseInfo-compatible concrete types require their own complete schema.
"""
import struct
from toz_character_codec import Reader
from toz_inventory_codec import ITEM_QUERY_RESULT

ITEM_UPDATE=0x5BF3E249
ITEM_BASE=0xC9F7ED09
BATTLE_ITEM=0x67EB3FEF
OUTFIT_ITEM=0xA8D55927
MAX_ENTRIES=1024
BASE_FIELDS={'item_db_id','storage_type_raw32','data_id','amount','create_date_raw64','update_date_raw64'}
OUTFIT_FIELDS={'slot_raw32','equip_character_type_raw32','color_slot_id_raw32','accessory_states','equip_datetime_raw64'}


def _selector(selector):
    if type(selector) is not int or selector not in (1,2,3):raise ValueError('Explicit verified selector1/2/3 required')


def _word(value,bits):
    if type(value) is not int or not 0<=value<(1<<bits):raise ValueError('Explicit raw unsigned bits required')
    return struct.pack('<I' if bits==32 else '<Q',value)


def _header(values):
    if values is None:return b'\x01'
    if type(values) is not list or len(values)>MAX_ENTRIES:raise ValueError('Bounded explicit list/null container required')
    return b'\x00'+struct.pack('<i',len(values))


def _count(reader):
    marker=reader.take(1)
    if marker==b'\x01':return None
    if marker!=b'\x00':raise ValueError('Noncanonical marker outside local support')
    n=struct.unpack('<i',reader.take(4))[0]
    if not 0<=n<=MAX_ENTRIES:raise ValueError('Count outside local support')
    return n


def _date(value):return _word(1,32)+_word(value,64)


def _read_date(reader):
    if reader.u32()!=1:raise ValueError('Only source-proven canonical date format1 supported')
    return reader.u64()


def _accessories(values):
    output=_header(values);seen=set()
    for value in values or []:
        if type(value) is not tuple or len(value)!=2:raise ValueError('Accessory raw32 key/value pair required')
        key,state=value;raw=_word(key,32)+_word(state,32)
        if key in seen:raise ValueError('Duplicate accessory key outside local support')
        seen.add(key);output+=raw
    return output


def _read_accessories(reader):
    n=_count(reader)
    if n is None:return None
    values=[];seen=set()
    for _ in range(n):
        key,state=reader.u32(),reader.u32()
        if key in seen:raise ValueError('Duplicate accessory key outside local support')
        seen.add(key);values.append((key,state))
    return values


def encode_item(item,*,selector):
    _selector(selector)
    if type(item) is not dict:raise ValueError('Nonnull explicit supported item object required')
    kind=item.get('type')
    if kind not in ('ItemBaseInfo','BattleItemInfo','OutfitItemInfo'):raise ValueError('Unknown concrete item schema')
    expected=BASE_FIELDS|{'type'}|(OUTFIT_FIELDS if kind=='OutfitItemInfo' else set())
    if set(item)!=expected:raise ValueError('Missing or extra item fields; do not silently discard state')
    tag=OUTFIT_ITEM if kind=='OutfitItemInfo' else (BATTLE_ITEM if kind=='BattleItemInfo' else ITEM_BASE)
    raw=(b'\x00'+_word(tag,32)+_word(item['item_db_id'],64)+_word(item['storage_type_raw32'],32)
         +_word(item['data_id'],64)+_word(item['amount'],64)+_date(item['create_date_raw64'])+_date(item['update_date_raw64']))
    if kind=='OutfitItemInfo':
        raw+=(_word(item['slot_raw32'],32)+_word(item['equip_character_type_raw32'],32)+_word(item['color_slot_id_raw32'],32)
              +_accessories(item['accessory_states'])+_date(item['equip_datetime_raw64']))
    return raw


def _read_item(reader):
    if reader.take(1)!=b'\x00':raise ValueError('Null Changed/queried item is not safe to import')
    tag=reader.u32()
    if tag not in (ITEM_BASE,BATTLE_ITEM,OUTFIT_ITEM):raise ValueError('Unknown concrete item cannot be skipped safely')
    kind='OutfitItemInfo' if tag==OUTFIT_ITEM else ('BattleItemInfo' if tag==BATTLE_ITEM else 'ItemBaseInfo')
    result={'type':kind,
            'item_db_id':reader.u64(),'storage_type_raw32':reader.u32(),'data_id':reader.u64(),'amount':reader.u64(),
            'create_date_raw64':_read_date(reader),'update_date_raw64':_read_date(reader)}
    if tag==OUTFIT_ITEM:
        result.update(slot_raw32=reader.u32(),equip_character_type_raw32=reader.u32(),color_slot_id_raw32=reader.u32(),
                      accessory_states=_read_accessories(reader),equip_datetime_raw64=_read_date(reader))
    return result


def decode_item(body,*,selector):
    _selector(selector);reader=Reader(body);item=_read_item(reader);reader.finish();return item


def _items(values,selector):
    output=_header(values);seen=set()
    for item in values or []:
        encoded=encode_item(item,selector=selector);identity=item['item_db_id']
        if identity in seen:raise ValueError('Duplicate changed item ID outside local support')
        seen.add(identity);output+=encoded
        if len(output)>262144:raise ValueError('Aggregate items exceed local body limit')
    return output


def _read_items(reader):
    n=_count(reader)
    if n is None:return None
    values=[];seen=set()
    for _ in range(n):
        item=_read_item(reader)
        if item['item_db_id'] in seen:raise ValueError('Duplicate item ID outside local support')
        seen.add(item['item_db_id']);values.append(item)
    return values


def encode_item_update(*,changed_items,deleted_item_db_ids,selector):
    _selector(selector)
    deleted=_header(deleted_item_db_ids);seen=set()
    for identity in deleted_item_db_ids or []:
        raw=_word(identity,64)
        if identity in seen:raise ValueError('Duplicate deleted ID outside local support')
        seen.add(identity);deleted+=raw
    result=b'\x00'+_word(ITEM_UPDATE,32)+_items(changed_items,selector)+deleted
    if len(result)>262144:raise ValueError('ItemUpdate exceeds local body limit')
    return result


def decode_item_update(body,*,selector):
    _selector(selector);reader=Reader(body);reader.typed(ITEM_UPDATE)
    changed=_read_items(reader);n=_count(reader);deleted=None if n is None else [];seen=set()
    for _ in range(n or 0):
        value=reader.u64()
        if value in seen:raise ValueError('Duplicate deleted ID outside local support')
        seen.add(value);deleted.append(value)
    reader.finish();return {'changed_items':changed,'deleted_item_db_ids':deleted}


def decode_item_query_result(body,*,selector):
    _selector(selector);reader=Reader(body);reader.typed(ITEM_QUERY_RESULT)
    sid,result=reader.u64(),reader.u32();items=_read_items(reader);reader.finish()
    return {'sid':sid,'result_raw32':result,'items':items}


def encode_item_query_result(*,sid,result_raw32,items,selector):
    _selector(selector)
    if type(sid) is not int or not 0<sid<=0xffffffffffffffff:raise ValueError('Explicit positive SID required')
    body=b'\x00'+_word(ITEM_QUERY_RESULT,32)+_word(sid,64)+_word(result_raw32,32)+_items(items,selector)
    if len(body)>262144:raise ValueError('ItemQueryResult exceeds local body limit')
    return body
