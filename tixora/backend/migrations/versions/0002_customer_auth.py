"""Single-use customer login links and revocable customer sessions."""
from alembic import op
import sqlalchemy as sa
revision='0002'
down_revision='0001'
branch_labels=None
depends_on=None

def upgrade():
    op.create_table('customer_login_links', sa.Column('id',sa.Integer(),primary_key=True), sa.Column('email',sa.String(254),nullable=False), sa.Column('token_hash',sa.String(64),nullable=False), sa.Column('expires_at',sa.DateTime(timezone=True),nullable=False), sa.Column('used_at',sa.DateTime(timezone=True),nullable=True))
    op.create_index('ix_customer_login_links_email','customer_login_links',['email'])
    op.create_index('ix_customer_login_links_token_hash','customer_login_links',['token_hash'],unique=True)
    op.create_index('ix_customer_login_links_expires_at','customer_login_links',['expires_at'])
    op.create_table('customer_sessions', sa.Column('id',sa.Integer(),primary_key=True), sa.Column('user_id',sa.Integer(),sa.ForeignKey('users.id',ondelete='CASCADE'),nullable=False), sa.Column('token_hash',sa.String(64),nullable=False), sa.Column('expires_at',sa.DateTime(timezone=True),nullable=False))
    op.create_index('ix_customer_sessions_user_id','customer_sessions',['user_id'])
    op.create_index('ix_customer_sessions_token_hash','customer_sessions',['token_hash'],unique=True)
    op.create_index('ix_customer_sessions_expires_at','customer_sessions',['expires_at'])

def downgrade():
    op.drop_table('customer_sessions')
    op.drop_table('customer_login_links')
