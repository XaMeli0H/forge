"""одна доска: цели становятся карточками, подзадачи — чек-листами

Revision ID: 0015
Revises: 0014
Create Date: 2026-08-23

Необратима по данным: downgrade возвращает колонки, но не подзадачи и не
принадлежность досок целям. Перенос живых данных лежит функцией в
app/one_board_migration.py — так его можно прогнать тестом.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.one_board_migration import migrate_to_one_board

revision: str = '0015'
down_revision: Union[str, Sequence[str], None] = '0014'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'card_checklists',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('card_id', sa.UUID(), nullable=False),
        sa.Column('name', sa.Text(), nullable=False),
        sa.Column('sort_order', sa.Integer(), server_default='0', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['card_id'], ['cards.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_card_checklists_card_id'), 'card_checklists', ['card_id'])

    op.create_table(
        'checklist_items',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('checklist_id', sa.UUID(), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('done', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('done_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('sort_order', sa.Integer(), server_default='0', nullable=False),
        sa.Column('generated_card_id', sa.UUID(), nullable=True),
        sa.ForeignKeyConstraint(['checklist_id'], ['card_checklists.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['generated_card_id'], ['cards.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('generated_card_id'),
    )
    op.create_index(op.f('ix_checklist_items_checklist_id'), 'checklist_items', ['checklist_id'])

    # Две ссылки между целью и карточкой. goals.card_id создаётся отдельным
    # ALTER TABLE (use_alter в модели) — таблицы ссылаются друг на друга.
    op.add_column('cards', sa.Column('goal_id', sa.UUID(), nullable=True))
    op.create_foreign_key('fk_cards_goal_id', 'cards', 'goals', ['goal_id'], ['id'],
                          ondelete='SET NULL')
    op.create_index(op.f('ix_cards_goal_id'), 'cards', ['goal_id'])

    op.add_column('goals', sa.Column('card_id', sa.UUID(), nullable=True))
    op.create_foreign_key('fk_goals_card_id', 'goals', 'cards', ['card_id'], ['id'],
                          ondelete='CASCADE')
    op.create_unique_constraint('uq_goals_card_id', 'goals', ['card_id'])

    # Данные: цели → карточки, задачи → цели, подзадачи → чек-листы, снос
    # parent_card_id и boards.goal_id.
    migrate_to_one_board(op.get_bind())


def downgrade() -> None:
    """Возвращает колонки, но не данные: подзадачи и принадлежность досок
    целям восстановить неоткуда."""
    op.add_column('boards', sa.Column('goal_id', sa.UUID(), nullable=True))
    op.create_foreign_key('fk_boards_goal_id', 'boards', 'goals', ['goal_id'], ['id'],
                          ondelete='CASCADE')
    op.alter_column('cards', 'column_id', nullable=True)
    op.add_column('cards', sa.Column('parent_card_id', sa.UUID(), nullable=True))
    op.create_foreign_key('fk_cards_parent_card_id', 'cards', 'cards',
                          ['parent_card_id'], ['id'], ondelete='CASCADE')

    op.drop_constraint('uq_goals_card_id', 'goals', type_='unique')
    op.drop_constraint('fk_goals_card_id', 'goals', type_='foreignkey')
    op.drop_column('goals', 'card_id')
    op.drop_index(op.f('ix_cards_goal_id'), table_name='cards')
    op.drop_constraint('fk_cards_goal_id', 'cards', type_='foreignkey')
    op.drop_column('cards', 'goal_id')

    op.drop_index(op.f('ix_checklist_items_checklist_id'), table_name='checklist_items')
    op.drop_table('checklist_items')
    op.drop_index(op.f('ix_card_checklists_card_id'), table_name='card_checklists')
    op.drop_table('card_checklists')
